"""The program a cli-family run judges: its argv, its `--describe`, its declarations.

A cli rule says what must hold and the subject says who is judged. The
subject was only ever the product's own CLI, fixed in its wiring, and the
rules named that product's commands, so the family could judge nothing
else. Here the subject is any argv, and a rule names the commands it needs
by what they are (a read-only command, a mutating command) rather than by name. The subject's own `--describe` says which
commands those are.

What `--describe` can't say comes from the subject's `miri-cli.json`
(`cli_declarations`). A run may also carry the previous release's
`--describe` (`--previous FILE`), and it may watch an invocation: stdin
closed, an empty folder, the network trapped (`cli_trap`).
"""

from __future__ import annotations

import json
import os
import subprocess
import tempfile
import threading
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Final

from pydantic import BaseModel, ConfigDict

from ..artifact import NoArtifact
from ..config import current
from ..json_types import JsonObject, JsonValue
from .cli_declarations import STANDARD_CODES, Declarations, load_declarations
from .cli_trap import NetworkTrap

#: One CLI invocation must finish well inside this.
INVOKE_TIMEOUT_SECONDS: Final[float] = 60.0
#: An observed run, with stdin closed in an empty folder, that has not
#: finished by now is taken to be waiting for input (MIRI-CLI-006).
OBSERVE_TIMEOUT_SECONDS: Final[float] = 30.0
#: The prefix of the empty folder an observed run starts in.
OBSERVE_FOLDER_PREFIX: Final[str] = "miri-observe-"
#: The introspection flag every subject is asked first.
DESCRIBE_FLAG: Final[str] = "--describe"
#: How a describe-v2 document says what it is: its `$schema` names the
#: schema file, or, without one, its `schema_version` is "2".
SCHEMA_KEY: Final[str] = "$schema"
SCHEMA_VERSION_KEY: Final[str] = "schema_version"
DESCRIBE_V2_MARK: Final[str] = "describe-v2"
DESCRIBE_V2_VERSION: Final[str] = "2"
PROBLEM_NO_ANSWER: Final[str] = "the subject did not answer {flag}: {reason}"
PROBLEM_EXIT: Final[str] = "{flag} exited {code}"
PROBLEM_NOT_JSON: Final[str] = "{flag} printed no JSON document (starts: {start!r})"
PROBLEM_NO_COMMANDS: Final[str] = "{flag} lists no commands"
PROBLEM_NO_PREVIOUS: Final[str] = "the previous release's --describe {path} {reason}"
PROBLEM_TIMED_OUT: Final[str] = (
    "did not finish in {seconds:g} s with stdin closed, so it is waiting for "
    "input or hung"
)
PROBLEM_NOT_STARTED: Final[str] = "could not be started: {reason}"
#: The keys of a describe-v2 command's error code entry.
KEY_ERROR_CODES: Final[str] = "error_codes"
KEY_CODE: Final[str] = "code"
#: The keys a surface walk reads from a command entry.
KEY_COMMANDS: Final[str] = "commands"
KEY_SUBCOMMANDS: Final[str] = "subcommands"
KEY_FLAGS: Final[str] = "flags"
KEY_NAME: Final[str] = "name"

#: A surface: a command path, or a command path and one of its flags.
Surface = tuple[str, ...]


def surfaces_of(entries: JsonValue, parents: Surface = ()) -> set[Surface]:
    """Every command path and flag a `--describe` command list declares.

    Args:
        entries: A `commands` or `subcommands` array.
        parents: The command path above these entries.

    Returns:
        Each command as its path, and each flag as its command's path
        followed by the flag.
    """
    found: set[Surface] = set()
    for entry in entries if isinstance(entries, list) else []:
        name = entry.get(KEY_NAME) if isinstance(entry, dict) else None
        if not isinstance(entry, dict) or not isinstance(name, str):
            continue
        path = (*parents, name)
        found.add(path)
        flags = entry.get(KEY_FLAGS)
        for flag in flags if isinstance(flags, list) else []:
            flag_name = flag.get(KEY_NAME) if isinstance(flag, dict) else None
            if isinstance(flag_name, str):
                found.add((*path, flag_name))
        found |= surfaces_of(entry.get(KEY_SUBCOMMANDS), path)
    return found


class DescribedCommand(BaseModel):
    """The part of a `--describe` command entry a rule reads.

    Attributes:
        name: The command.
        mutating: Whether it changes state.
        destructive: Whether it runs untrusted code or destroys data.
        open_world: Whether it reaches off the machine (describe-v2);
            None when the entry does not say.
        uses_model: Whether it calls a language model (describe-v2);
            None when the entry does not say, which MIRI-CLIX-001 tells
            apart from false.
    """

    model_config = ConfigDict(frozen=True)

    name: str
    mutating: bool = False
    destructive: bool = False
    open_world: bool | None = None
    uses_model: bool | None = None

    def declared_safe(self) -> bool:
        """Whether the entry declares the command safe to run with no arguments.

        The owner's run policy for J4: a command runs bare only when its
        entry says false, in so many words, to all four of mutating,
        destructive, open_world and uses_model. The schema reads an absent
        field as false, but an absent field is a question nobody answered,
        so it is not enough to start a program on. A describe-v1 entry has
        no open_world or uses_model, so nothing in it qualifies.

        Returns:
            True when all four are present and false.
        """
        declared = (
            self.mutating if "mutating" in self.model_fields_set else None,
            self.destructive if "destructive" in self.model_fields_set else None,
            self.open_world,
            self.uses_model,
        )
        return all(value is False for value in declared)


class CommandSelector(BaseModel):
    """Which commands a rule wants, by what they are.

    Attributes:
        mutating: Only commands with this `mutating` mark, when set.
        destructive: Only commands with this `destructive` mark, when set.
        safe: Only commands that are (or are not) declared safe to run
            with no arguments, when set (`DescribedCommand.declared_safe`).
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    mutating: bool | None = None
    destructive: bool | None = None
    safe: bool | None = None

    def admits(self, command: DescribedCommand) -> bool:
        """Whether a command is one the rule wants.

        Args:
            command: The command's `--describe` entry.

        Returns:
            True when every set condition holds.
        """
        return (
            (self.mutating is None or command.mutating is self.mutating)
            and (self.destructive is None or command.destructive is self.destructive)
            and (self.safe is None or command.declared_safe() is self.safe)
        )

    def said(self) -> str:
        """The selector in words, for a failure that found no command.

        Returns:
            Its conditions, or "any".
        """
        parts = [
            *([] if self.mutating is None else [f"mutating: {self.mutating}"]),
            *([] if self.destructive is None else [f"destructive: {self.destructive}"]),
            *([] if self.safe is None else [f"declared safe to run bare: {self.safe}"]),
        ]
        return ", ".join(parts) or "any"


@dataclass(frozen=True)
class Ran:
    """One finished invocation of the subject.

    Attributes:
        returncode: Its exit status.
        stdout: What it printed.
        stderr: What it printed on the diagnostic channel.
    """

    returncode: int
    stdout: str
    stderr: str


@dataclass(frozen=True)
class Observed:
    """One invocation watched: stdin closed, an empty folder, the network trapped.

    Attributes:
        argv: The arguments after the subject.
        ran: What it did, or None when it did not finish.
        problem: Why it did not finish; empty when it did.
        timed_out: Whether it was still running at the deadline.
        reaches: The hosts it asked the network trap for.
    """

    argv: tuple[str, ...]
    ran: Ran | None
    problem: str = ""
    timed_out: bool = False
    reaches: tuple[str, ...] = ()


@dataclass(frozen=True)
class DescribeReading:
    """The subject's `--describe`, read once, or why it could not be.

    Attributes:
        document: The parsed document, or None.
        commands: Its command entries, in its order.
        problem: Why there is no usable document; empty when there is.
    """

    document: JsonObject | None = None
    commands: tuple[DescribedCommand, ...] = ()
    problem: str = ""

    @property
    def is_v2(self) -> bool:
        """Whether the document is describe-v2.

        Decided as MIRI-CLIX-001 says a linter decides it: by `$schema`,
        or by `schema_version` where the document declares no `$schema`.

        Returns:
            True for a describe-v2 document.
        """
        if self.document is None:
            return False
        schema = self.document.get(SCHEMA_KEY)
        if isinstance(schema, str):
            return DESCRIBE_V2_MARK in schema
        return self.document.get(SCHEMA_VERSION_KEY) == DESCRIBE_V2_VERSION

    def surfaces(self) -> set[Surface]:
        """Every command path and flag the document declares.

        Returns:
            The surfaces; empty when there is no document.
        """
        if self.document is None:
            return set()
        return surfaces_of(self.document.get(KEY_COMMANDS))

    def error_codes(self) -> list[str]:
        """The codes the document's commands declare, beyond the standard's five.

        Read from each command's describe-v2 `error_codes`, where an entry
        is a bare code or an object with a `code`.

        Returns:
            Each code once, in first-seen order; empty for describe-v1.
        """
        if self.document is None or not self.is_v2:
            return []
        found: list[str] = []
        entries = self.document.get(KEY_COMMANDS)
        for entry in entries if isinstance(entries, list) else []:
            codes = entry.get(KEY_ERROR_CODES) if isinstance(entry, dict) else None
            for item in codes if isinstance(codes, list) else []:
                code = item.get(KEY_CODE) if isinstance(item, dict) else item
                if isinstance(code, str) and code not in STANDARD_CODES:
                    found.append(code)
        return list(dict.fromkeys(found))


def read_describe(text: str, flag: str = DESCRIBE_FLAG) -> DescribeReading:
    """Parse a `--describe` document.

    Args:
        text: What the subject printed, or a saved copy.
        flag: Where the text came from, for the problem.

    Returns:
        The document and its commands, or the problem.
    """
    try:
        document = json.loads(text)
    except ValueError:
        return DescribeReading(
            problem=PROBLEM_NOT_JSON.format(flag=flag, start=text[:60])
        )
    entries = document.get("commands") if isinstance(document, dict) else None
    if not isinstance(entries, list) or not entries:
        return DescribeReading(
            document=document if isinstance(document, dict) else None,
            problem=PROBLEM_NO_COMMANDS.format(flag=flag),
        )
    commands = tuple(
        DescribedCommand.model_validate(entry)
        for entry in entries
        if isinstance(entry, dict) and isinstance(entry.get("name"), str)
    )
    return DescribeReading(document=document, commands=commands)


def load_previous(path: Path) -> DescribeReading:
    """Read the previous release's saved `--describe` (`--previous FILE`).

    Args:
        path: The saved JSON.

    Returns:
        The reading; its problem says why the file is unusable.
    """
    try:
        text = path.read_text(encoding="utf-8")
    except OSError as error:
        return DescribeReading(
            problem=PROBLEM_NO_PREVIOUS.format(
                path=path, reason=f"cannot be read: {error}"
            )
        )
    return read_describe(text, flag=str(path))


@dataclass(frozen=True)
class CliSubject(NoArtifact):
    """The program under judgement, and what it says about itself.

    A behavioural family examines no archive, so the subject stands where
    an artifact would: every cli rule receives it as its context.

    Attributes:
        argv: The command that starts the subject.
        declarations: What its `miri-cli.json` declares.
        previous: The previous release's `--describe`, when the run was
            given one (`--previous FILE`); the checks that diff releases
            need it.
        network: Whether the judge may reach the network itself
            (`--network`), as opposed to the subject doing so.
    """

    argv: tuple[str, ...]
    declarations: Declarations = field(default_factory=Declarations)
    previous: DescribeReading | None = None
    network: bool = False
    _lock: threading.Lock = field(
        default_factory=threading.Lock, init=False, repr=False, compare=False
    )
    _cache: dict[str, DescribeReading] = field(
        default_factory=dict, init=False, repr=False, compare=False
    )

    @classmethod
    def configured(cls, family: str) -> CliSubject:
        """The subject the product's wiring names for a family.

        Args:
            family: The family.

        Returns:
            The subject, with the declarations the wiring names.
        """
        config = current().family_config(family)
        return cls(
            argv=tuple(config.subject),
            declarations=load_declarations(config.declarations),
        )

    def run(
        self,
        argv: Sequence[str],
        stdin: str = "",
        *,
        cwd: Path | None = None,
        env: Mapping[str, str] | None = None,
        timeout: float = INVOKE_TIMEOUT_SECONDS,
    ) -> Ran:
        """Invoke the subject once.

        Args:
            argv: Arguments after the subject's own.
            stdin: Text for its stdin; the default closes the stream, so
                a subject that reads gets end-of-file rather than a hang.
            cwd: The folder it starts in; the judge's own when None.
            env: Its environment; the judge's own when None.
            timeout: How long it may take.

        Returns:
            What it did.

        Raises:
            OSError: When it cannot be started.
            subprocess.TimeoutExpired: When it does not finish in time.
        """
        completed = subprocess.run(
            [*self._program(cwd), *argv],
            input=stdin,
            capture_output=True,
            text=True,
            timeout=timeout,
            cwd=cwd,
            env=env,
        )
        return Ran(completed.returncode, completed.stdout, completed.stderr)

    def _program(self, cwd: Path | None) -> tuple[str, ...]:
        """The subject's argv, made to work from another folder.

        A relative path in it, such as `./tool` or the script in
        `python ./tool.py`, names a file in the judge's folder, so a run
        that starts elsewhere gets the absolute path. A word with no
        separator is left alone: `tool` is looked up on PATH.

        Args:
            cwd: The folder the run starts in, or None for the judge's.

        Returns:
            The argv to start.
        """
        if cwd is None:
            return self.argv
        return tuple(
            str(Path(item).resolve())
            if os.sep in item and not Path(item).is_absolute() and Path(item).exists()
            else item
            for item in self.argv
        )

    def observe(
        self, argv: Sequence[str], timeout: float = OBSERVE_TIMEOUT_SECONDS
    ) -> Observed:
        """Invoke the subject with stdin closed, in an empty folder, behind the trap.

        Args:
            argv: Arguments after the subject's own.
            timeout: How long it may take before it counts as waiting.

        Returns:
            What it did and which hosts it asked the trap for.
        """
        with (
            tempfile.TemporaryDirectory(prefix=OBSERVE_FOLDER_PREFIX) as folder,
            NetworkTrap() as trap,
        ):
            environment = trap.env(dict(os.environ))
            try:
                ran = self.run(argv, cwd=Path(folder), env=environment, timeout=timeout)
            except subprocess.TimeoutExpired:
                return Observed(
                    tuple(argv),
                    None,
                    PROBLEM_TIMED_OUT.format(seconds=timeout),
                    timed_out=True,
                    reaches=trap.reaches(),
                )
            except OSError as error:
                return Observed(
                    tuple(argv), None, PROBLEM_NOT_STARTED.format(reason=error)
                )
            return Observed(tuple(argv), ran, reaches=trap.reaches())

    def removed_surfaces(self) -> list[list[str]]:
        """The surfaces a release removed, as the argv that calls each.

        MIRI-CLI-033 finds them the standard's way, by diffing the previous
        release's `--describe` against the current one, and adds the ones
        `miri-cli.json` lists, which give the exact argv for a flag the
        diff can only place on its command. A flag whose command went too
        is left to its command.

        Returns:
            Each removed surface once, the declared ones first.
        """
        found = [list(removed.argv) for removed in self.declarations.removed_surfaces]
        current = self.describe()
        if self.previous is not None and not current.problem:
            gone = self.previous.surfaces() - current.surfaces()
            found.extend(
                list(surface)
                for surface in sorted(gone)
                if not any(surface[:end] in gone for end in range(1, len(surface)))
            )
        unique = dict.fromkeys(tuple(argv) for argv in found)
        return [list(argv) for argv in unique]

    def own_codes(self) -> list[str]:
        """The error codes the subject adds to the standard's five.

        A describe-v2 document lists them per command, and the judge reads
        them there; a describe-v1 subject declares them in its
        `miri-cli.json` (the owner's decision for J4).

        Returns:
            The codes.
        """
        reading = self.describe()
        if reading.is_v2:
            return reading.error_codes()
        return self.declarations.codes()

    def describe(self) -> DescribeReading:
        """The subject's `--describe`, run once per subject.

        Returns:
            The document and its commands, or the problem.
        """
        with self._lock:
            if DESCRIBE_FLAG not in self._cache:
                self._cache[DESCRIBE_FLAG] = self._read_describe()
            return self._cache[DESCRIBE_FLAG]

    def _read_describe(self) -> DescribeReading:
        """Run `--describe` and parse it.

        Returns:
            The reading.
        """
        try:
            ran = self.run([DESCRIBE_FLAG])
        except (OSError, subprocess.TimeoutExpired) as error:
            return DescribeReading(
                problem=PROBLEM_NO_ANSWER.format(flag=DESCRIBE_FLAG, reason=error)
            )
        if ran.returncode != 0:
            return DescribeReading(
                problem=PROBLEM_EXIT.format(flag=DESCRIBE_FLAG, code=ran.returncode)
            )
        return read_describe(ran.stdout)

    def commands(self, selector: CommandSelector) -> tuple[list[str], str]:
        """The commands a selector admits, in `--describe`'s order.

        Args:
            selector: What the rule wants.

        Returns:
            Their names, and why none could be chosen when `--describe`
            is unusable (empty otherwise).
        """
        reading = self.describe()
        if reading.problem:
            return [], reading.problem
        return [c.name for c in reading.commands if selector.admits(c)], ""
