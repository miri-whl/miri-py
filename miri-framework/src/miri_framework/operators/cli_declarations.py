"""What a CLI says about itself that its `--describe` can't: `miri-cli.json`.

A subject's owner writes this small file beside the program: the surfaces
a release removed, which MIRI-CLI-033 calls, and, for a describe-v1
subject, the error codes the tool adds to the standard's five. A
describe-v2 document lists those codes per command, and the judge reads
them there. The format is the one proposed in the shared-layout plan
(`answers-2.md`, item 3).
"""

from __future__ import annotations

from pathlib import Path
from typing import Final, Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator

from ..json_types import JsonObject, JsonValue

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
