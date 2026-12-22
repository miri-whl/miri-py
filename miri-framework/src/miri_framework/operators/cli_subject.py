"""The program a cli-family run judges: its argv, its `--describe`, its declarations.

A cli rule says what must hold and the subject says who is judged. The
subject was only ever the product's own CLI, fixed in its wiring, and the
rules named that product's commands, so the family could judge nothing
else. Here the subject is any argv, and a rule names the commands it needs
by what they are (a read-only command, a mutating command) rather than by name. The subject's own `--describe` says which
commands those are.

What `--describe` (cli-describe-v1) can't say comes from a small file the
subject's owner writes, `miri-cli.json`: the surfaces a release removed,
which MIRI-CLI-033 calls, and the error codes the tool adds to the
standard's five. The format is the one proposed in the shared-layout plan
(`answers-2.md`, item 3), and it is read until `describe-v2.json` can carry
the codes itself.
"""

from __future__ import annotations

import json
import subprocess
import threading
from collections.abc import Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Final, Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator

from ..artifact import NoArtifact
from ..config import current
from ..json_types import JsonObject, JsonValue

#: One CLI invocation must finish well inside this.
INVOKE_TIMEOUT_SECONDS: Final[float] = 60.0
#: The introspection flag every subject is asked first.
DESCRIBE_FLAG: Final[str] = "--describe"
#: How a describe-v2 document says what it is: its `$schema` names the
#: schema file, or, without one, its `schema_version` is "2".
SCHEMA_KEY: Final[str] = "$schema"
SCHEMA_VERSION_KEY: Final[str] = "schema_version"
DESCRIBE_V2_MARK: Final[str] = "describe-v2"
DESCRIBE_V2_VERSION: Final[str] = "2"
#: What a subject's owner names the declarations file, in the folder the
#: run starts from unless a path is given.
DECLARATIONS_FILENAME: Final[str] = "miri-cli.json"
#: The standard's five codes (error-envelope.md §4). A tool's own code may
#: not reuse one of these names (§5).
STANDARD_CODES: Final[frozenset[str]] = frozenset(
    {"TRANSIENT", "VALIDATION", "AUTH", "CONFIRMATION_REQUIRED", "FLAG_REMOVED"}
)
CODE_PATTERN: Final[str] = r"^[A-Z][A-Z0-9_]*$"
#: The five, in order, as the schema lists them.
STANDARD_CODE_NAMES: Final[list[JsonValue]] = [*sorted(STANDARD_CODES)]
SCHEMA_DRAFT: Final[str] = "https://json-schema.org/draft/2020-12/schema"
SCHEMA_ID: Final[str] = "https://miri-whl.github.io/schemas/miri-cli-v1.json"
#: The schema file, beside this module.
SCHEMA_PATH: Final[Path] = Path(__file__).with_name("miri-cli-v1.json")

ERROR_SHADOWS: Final[str] = (
    "{code} is one of the standard's five codes; a tool's own code may not "
    "reuse a standard name (error-envelope.md §5)"
)
ERROR_UNREADABLE: Final[str] = "{path} is not a valid {name}: {reason}"
PROBLEM_NO_ANSWER: Final[str] = "the subject did not answer {flag}: {reason}"
PROBLEM_EXIT: Final[str] = "{flag} exited {code}"
PROBLEM_NOT_JSON: Final[str] = "{flag} printed no JSON document (starts: {start!r})"
PROBLEM_NO_COMMANDS: Final[str] = "{flag} lists no commands"


class DeclarationsError(ValueError):
    """A declarations file that exists and does not hold the format."""


class DeclaredCode(BaseModel):
    """An error code a tool adds to the standard's five.

    Attributes:
        code: The code, UPPER_SNAKE.
        meaning: What it says happened.
        retryable: Whether the same call can succeed later.
    """

    model_config = ConfigDict(
        frozen=True,
        extra="forbid",
        json_schema_extra={
            "description": "An error code a tool adds to the standard's five."
        },
    )

    code: str = Field(
        pattern=CODE_PATTERN,
        description="The code, UPPER_SNAKE, and not one of the standard's five.",
        json_schema_extra={"not": {"enum": STANDARD_CODE_NAMES}},
    )
    meaning: str = Field(default="", description="What it says happened.")
    retryable: bool = Field(
        default=False, description="Whether the same call can succeed later."
    )

    @field_validator("code")
    @classmethod
    def _not_a_standard_name(cls, code: str) -> str:
        """Refuse a code that shadows one of the standard's.

        Args:
            code: The declared code.

        Returns:
            The code.

        Raises:
            ValueError: When it is a standard name.
        """
        if code in STANDARD_CODES:
            raise ValueError(ERROR_SHADOWS.format(code=code))
        return code


class DeclaredRemoval(BaseModel):
    """A command or flag a release removed, which must still answer with a teaching error.

    Attributes:
        argv: What to call, after the subject.
        removed_in: The release that removed it.
        replacement: What to use instead, if anything.
    """

    model_config = ConfigDict(
        frozen=True,
        extra="forbid",
        json_schema_extra={
            "description": "A command or flag a release removed, which must still answer with a teaching error."
        },
    )

    argv: list[str] = Field(
        min_length=1, description="What to call, after the program's own argv."
    )
    removed_in: str = Field(default="", description="The release that removed it.")
    replacement: str = Field(
        default="", description="What to use instead, if anything."
    )


class Declarations(BaseModel):
    """What a subject says about itself that `--describe` can't.

    Attributes:
        schema_version: The file format's version, the string "1".
        profile: The profile the tool claims, recorded and not yet acted on.
        error_codes: The codes the tool adds to the standard's.
        removed_surfaces: What MIRI-CLI-033 calls.
    """

    model_config = ConfigDict(
        frozen=True,
        extra="forbid",
        json_schema_extra={
            "description": "What a CLI says about itself that its --describe can't: miri-cli.json."
        },
    )

    schema_version: Literal["1"] = Field(
        default="1", description="The file format's version."
    )
    profile: str | None = Field(
        default=None,
        description="The profile the tool claims; recorded, not yet acted on.",
    )
    error_codes: list[DeclaredCode] = Field(
        default_factory=list,
        description="The error codes the tool adds to the standard's five.",
    )
    removed_surfaces: list[DeclaredRemoval] = Field(
        default_factory=list,
        description="Surfaces a release removed; the cli rule for removed surfaces calls each.",
    )

    def codes(self) -> list[str]:
        """The declared codes, by name.

        Returns:
            Each code, in the file's order.
        """
        return [declared.code for declared in self.error_codes]


def declarations_schema() -> JsonObject:
    """The JSON Schema of `miri-cli.json`, as `miri-cli-v1.json` ships it.

    Returns:
        The schema: the model's own, under a draft and an id.
    """
    return {
        "$schema": SCHEMA_DRAFT,
        "$id": SCHEMA_ID,
        **Declarations.model_json_schema(),
    }


def load_declarations(path: Path | None) -> Declarations:
    """Read a declarations file; a missing one declares nothing.

    Args:
        path: The file, or None for none.

    Returns:
        What it declares.

    Raises:
        DeclarationsError: When the file exists and is not valid.
    """
    if path is None or not path.is_file():
        return Declarations()
    try:
        return Declarations.model_validate_json(path.read_text(encoding="utf-8"))
    except ValidationError as error:
        raise DeclarationsError(
            ERROR_UNREADABLE.format(path=path, name=DECLARATIONS_FILENAME, reason=error)
        ) from error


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


class CommandSelector(BaseModel):
    """Which commands a rule wants, by what they are.

    Attributes:
        mutating: Only commands with this `mutating` mark, when set.
        destructive: Only commands with this `destructive` mark, when set.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    mutating: bool | None = None
    destructive: bool | None = None

    def admits(self, command: DescribedCommand) -> bool:
        """Whether a command is one the rule wants.

        Args:
            command: The command's `--describe` entry.

        Returns:
            True when every set condition holds.
        """
        return (self.mutating is None or command.mutating is self.mutating) and (
            self.destructive is None or command.destructive is self.destructive
        )

    def said(self) -> str:
        """The selector in words, for a failure that found no command.

        Returns:
            Its conditions, or "any".
        """
        parts = [
            *([] if self.mutating is None else [f"mutating: {self.mutating}"]),
            *([] if self.destructive is None else [f"destructive: {self.destructive}"]),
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


@dataclass(frozen=True)
class CliSubject(NoArtifact):
    """The program under judgement, and what it says about itself.

    A behavioural family examines no archive, so the subject stands where
    an artifact would: every cli rule receives it as its context.

    Attributes:
        argv: The command that starts the subject.
        declarations: What its `miri-cli.json` declares.
    """

    argv: tuple[str, ...]
    declarations: Declarations = field(default_factory=Declarations)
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

    def run(self, argv: Sequence[str], stdin: str = "") -> Ran:
        """Invoke the subject once.

        Args:
            argv: Arguments after the subject's own.
            stdin: Text for its stdin; the default closes the stream, so
                a subject that reads gets end-of-file rather than a hang.

        Returns:
            What it did.

        Raises:
            OSError: When it cannot be started.
            subprocess.TimeoutExpired: When it does not finish in time.
        """
        completed = subprocess.run(
            [*self.argv, *argv],
            input=stdin,
            capture_output=True,
            text=True,
            timeout=INVOKE_TIMEOUT_SECONDS,
        )
        return Ran(completed.returncode, completed.stdout, completed.stderr)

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
        try:
            document = json.loads(ran.stdout)
        except ValueError:
            return DescribeReading(
                problem=PROBLEM_NOT_JSON.format(
                    flag=DESCRIBE_FLAG, start=ran.stdout[:60]
                )
            )
        entries = document.get("commands") if isinstance(document, dict) else None
        if not isinstance(entries, list) or not entries:
            return DescribeReading(
                document=document if isinstance(document, dict) else None,
                problem=PROBLEM_NO_COMMANDS.format(flag=DESCRIBE_FLAG),
            )
        commands = tuple(
            DescribedCommand.model_validate(entry)
            for entry in entries
            if isinstance(entry, dict) and isinstance(entry.get("name"), str)
        )
        return DescribeReading(document=document, commands=commands)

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
