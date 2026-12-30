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
from .cli_declarations import Declarations, load_declarations
from .cli_trap import NetworkTrap
from .described import Described, DescribedCommand, DescribedUpdateCheck, Surface

#: The exit status of a usage error, which is how a CLI refuses an
#: invocation its parser doesn't accept.
EXIT_USAGE: Final[int] = 2
#: One CLI invocation must finish well inside this.
INVOKE_TIMEOUT_SECONDS: Final[float] = 60.0
#: An observed run, with stdin closed in an empty folder, that has not
#: finished by now is taken to be waiting for input (MIRI-CLI-006).
OBSERVE_TIMEOUT_SECONDS: Final[float] = 30.0
#: The prefix of the empty folder an observed run starts in.
OBSERVE_FOLDER_PREFIX: Final[str] = "miri-observe-"
#: The introspection flag every subject is asked first.
DESCRIBE_FLAG: Final[str] = "--describe"
PROBLEM_NO_ANSWER: Final[str] = "the subject did not answer {flag}: {reason}"
PROBLEM_EXIT: Final[str] = "{flag} exited {code}"
PROBLEM_NOT_JSON: Final[str] = "{flag} printed no JSON document (starts: {start!r})"
PROBLEM_NO_COMMANDS: Final[str] = "{flag} lists no commands"
PROBLEM_NO_PREVIOUS: Final[str] = "the previous release's --describe {path} {reason}"
#: Why a saved file is not JSON, by position only: the file is the
#: project's, and its words are not repeated in miri's own message
#: (MCP Conformance §5.2).
REASON_NOT_JSON: Final[str] = "is not JSON ({error} at line {line}, column {column})"
PROBLEM_TIMED_OUT: Final[str] = (
    "did not finish in {seconds:g} s with stdin closed, so it is waiting for "
    "input or hung"
)
PROBLEM_NOT_STARTED: Final[str] = "could not be started: {reason}"
MARK_MUTATING: Final[str] = "mutating"
MARK_DESTRUCTIVE: Final[str] = "destructive"
PROBLEM_MALFORMED: Final[str] = (
    "--describe's identity or support is not an object, or "
    "identity.build_info is not one"
)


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
            (self.mutating is None or command.marked(MARK_MUTATING) is self.mutating)
            and (
                self.destructive is None
                or command.marked(MARK_DESTRUCTIVE) is self.destructive
            )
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

    @classmethod
    def from_completed(cls, completed: subprocess.CompletedProcess[str]) -> Ran:
        """What a finished process did.

        Args:
            completed: The process, its streams captured as text.

        Returns:
            The invocation.
        """
        return cls(completed.returncode, completed.stdout, completed.stderr)

    def succeeded(self) -> bool:
        """Whether the subject exited 0.

        Returns:
            True for exit status 0.
        """
        return self.returncode == 0

    def refused(self) -> bool:
        """Whether the subject answered with a usage error.

        Returns:
            True for exit status 2.
        """
        return self.returncode == EXIT_USAGE


@dataclass(frozen=True)
class Attempt:
    """One invocation run as the subject would run anywhere, or why it didn't finish.

    Attributes:
        ran: What it did; None when it could not be started or timed out.
        problem: Why it didn't finish; empty when it did.
    """

    ran: Ran | None
    problem: str = ""

    def succeeded(self) -> Ran | None:
        """The run, when it finished and exited 0.

        Returns:
            The run, or None.
        """
        return self.ran if self.ran is not None and self.ran.succeeded() else None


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
        document: The document, or None when the subject printed no JSON
            object.
        problem: Why the document can't be used to choose commands; empty
            when it can. A document with no commands has one.
    """

    document: Described | None = None
    problem: str = ""

    @property
    def is_v2(self) -> bool:
        """Whether the document is describe-v2.

        Returns:
            True for a describe-v2 document.
        """
        return self.document is not None and self.document.is_v2

    @property
    def commands(self) -> tuple[DescribedCommand, ...]:
        """The document's commands, in its order.

        Returns:
            The commands; empty when there is no document.
        """
        return self.document.commands if self.document is not None else ()

    @property
    def update_check(self) -> DescribedUpdateCheck | None:
        """Where the document says the subject looks for updates.

        Returns:
            The pointer; None when the document has none, or there is no
            document.
        """
        return self.document.update_check if self.document is not None else None

    def blocks(self) -> Described | None:
        """The document, when its identity and support blocks can be read.

        Returns:
            The document; None when there is none, or a block the
            identity rules read isn't an object (`blocks_problem` says
            which).
        """
        if self.document is None or self.document.malformed():
            return None
        return self.document

    def blocks_problem(self) -> str:
        """Why `blocks` gave nothing.

        Returns:
            The problem.
        """
        return PROBLEM_MALFORMED if self.document is not None else self.problem

    def surfaces(self) -> set[Surface]:
        """Every command path and flag the document declares.

        Returns:
            The surfaces; empty when there is no document.
        """
        return self.document.surfaces() if self.document is not None else set()

    def error_codes(self) -> list[str]:
        """The codes the document's commands declare, beyond the standard's five.

        Read from each command's describe-v2 `error_codes`, where an entry
        is a bare code or an object with a `code`.

        Returns:
            Each code once, in first-seen order; empty for describe-v1.
        """
        return self.document.error_codes() if self.document is not None else []


def outermost(surfaces: set[Surface]) -> list[Surface]:
    """The surfaces whose command is not itself in the set.

    A diff of two releases finds a removed or added command and each of
    its flags; the command stands for them.

    Args:
        surfaces: The surfaces a diff found.

    Returns:
        Those not under another in the set, sorted.
    """
    return [
        surface
        for surface in sorted(surfaces)
        if not any(surface[:end] in surfaces for end in range(1, len(surface)))
    ]


def read_describe(text: str, flag: str = DESCRIBE_FLAG) -> DescribeReading:
    """Parse a `--describe` document.

    Args:
        text: What the subject printed, or a saved copy.
        flag: Where the text came from, for the problem.

    Returns:
        The document and its commands, or the problem.
    """
    try:
        value = json.loads(text)
    except ValueError:
        return DescribeReading(
            problem=PROBLEM_NOT_JSON.format(flag=flag, start=text[:60])
        )
    document = Described.read(value)
    if document is None or not document.commands:
        return DescribeReading(
            document=document, problem=PROBLEM_NO_COMMANDS.format(flag=flag)
        )
    return DescribeReading(document=document)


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
    try:
        json.loads(text)
    except json.JSONDecodeError as error:
        reason = REASON_NOT_JSON.format(
            error=error.msg, line=error.lineno, column=error.colno
        )
        return DescribeReading(
            problem=PROBLEM_NO_PREVIOUS.format(path=path, reason=reason)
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
        declared_in: The `miri-cli.json` the declarations were read from,
            when one was named or looked for; the report states it.
    """

    argv: tuple[str, ...]
    declarations: Declarations = field(default_factory=Declarations)
    previous: DescribeReading | None = None
    network: bool = False
    declared_in: Path | None = None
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
            declared_in=config.declarations,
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
        return Ran.from_completed(completed)

    def attempt(self, argv: Sequence[str]) -> Attempt:
        """Invoke the subject once as it would run anywhere, network and all.

        Args:
            argv: Arguments after the subject's own.

        Returns:
            What it did, or why it didn't finish.
        """
        try:
            return Attempt(self.run(argv))
        except (OSError, subprocess.TimeoutExpired) as error:
            return Attempt(None, str(error))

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

    def previous_document(self) -> Described | None:
        """The previous release's `--describe`, when the run was given one.

        Returns:
            The document; None without one, or when the file held no JSON
            object.
        """
        return self.previous.document if self.previous is not None else None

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
        found.extend(list(surface) for surface in self.removed_since_previous())
        unique = dict.fromkeys(tuple(argv) for argv in found)
        return [list(argv) for argv in unique]

    def removed_since_previous(self) -> list[Surface]:
        """The surfaces the previous release declared and this one doesn't.

        Returns:
            Each removed surface, sorted, a flag left to its command when
            the command went too; empty without a previous release or a
            usable current `--describe`.
        """
        current = self.describe()
        if self.previous is None or current.problem:
            return []
        return outermost(self.previous.surfaces() - current.surfaces())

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
        if not ran.succeeded():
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
