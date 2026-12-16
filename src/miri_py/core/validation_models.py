"""Validation results and the messages they carry.

Split out of `core/models.py`, which crossed the project's ~700-line
cap at 722. The cap is a convention this repository states and, until
now, did not enforce — which is how two files drifted past it. Both
groups here are self-contained: nothing in this cluster referenced the
package and configuration models it sat beside, and nothing there
referenced this.

Re-exported from `core.models` so every existing dotted path keeps
working: `core.models.ValidationResult` is in the published
sdk-manifest, and a split is not a reason to move a name an agent has
already been told about.
"""

from __future__ import annotations

from collections.abc import Iterable
from enum import StrEnum
from typing import Final

from pydantic import BaseModel, ConfigDict, Field, model_validator


class MessageSeverity(StrEnum):
    """The severities a validation result reports, most severe first.

    Declaration order is the report order — `message_groups` iterates
    the enum rather than restating the sequence, so there is one place
    that says errors come before warnings.
    """

    ERRORS = "Errors"
    WARNINGS = "Warnings"
    SUGGESTIONS = "Suggestions"

    @property
    def icon(self) -> str:
        """The marker for this severity.

        It lives with the severity rather than in a renderer so a second
        renderer cannot pair a different icon with the same heading.
        Colour and bullet syntax stay the renderer's business.

        Returns:
            The icon.
        """
        return SEVERITY_ICONS[self]


SEVERITY_ICONS: Final[dict[MessageSeverity, str]] = {
    MessageSeverity.ERRORS: "❌",
    MessageSeverity.WARNINGS: "⚠",
    MessageSeverity.SUGGESTIONS: "💡",
}


class MessageGroup(BaseModel):
    """One severity's messages, ready for a report.

    Attributes:
        severity: Which severity these messages are. The heading and the
            icon both derive from it, so the two cannot disagree.
        messages: The messages themselves, in the order recorded.
    """

    model_config = ConfigDict(frozen=True)

    severity: MessageSeverity = Field(default=MessageSeverity.ERRORS)
    messages: list[str] = Field(default_factory=list)

    @property
    def label(self) -> str:
        """The heading, without decoration or count.

        Returns:
            The severity's name; a renderer appends the count in
            whatever form its output takes.
        """
        return self.severity.value

    @property
    def icon(self) -> str:
        """The marker for this group's severity.

        Returns:
            The icon.
        """
        return self.severity.icon

    def count(self) -> int:
        """How many messages this group holds.

        Returns:
            The message count, which a renderer puts in the heading.
        """
        return len(self.messages)

    def numbered(self) -> tuple[tuple[int, str], ...]:
        """The messages paired with their 1-based position.

        Renderers were calling ``enumerate(..., 1)`` themselves, which
        is where an accidental 0-based list comes from.

        Returns:
            (position, message) pairs, positions starting at 1.
        """
        return tuple(enumerate(self.messages, start=1))


class LabelledMessages(BaseModel):
    """Validation messages tagged with the source that produced them.

    Also what every `MiriValidator._validate_*` step returns. They
    returned `tuple[list[str], list[str]]` and every caller unpacked it
    by position, so a swap type-checked and turned errors into warnings.

    Attributes:
        errors: Findings that must be fixed.
        warnings: Findings that should be addressed.
    """

    model_config = ConfigDict(frozen=True)

    errors: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)

    @classmethod
    def combined(cls, parts: Iterable[LabelledMessages]) -> LabelledMessages:
        """Several steps' findings as one, in order.

        Args:
            parts: The findings to join.

        Returns:
            Every error, then every warning, each in the order given.
        """
        collected = list(parts)
        return cls(
            errors=[error for part in collected for error in part.errors],
            warnings=[warning for part in collected for warning in part.warnings],
        )


class IssueCounts(BaseModel):
    """How many findings of each kind a result carries.

    Attributes:
        errors: How many must be fixed.
        warnings: How many should be addressed.
        suggestions: How many would improve things.
    """

    model_config = ConfigDict(frozen=True)

    errors: int = Field(default=0)
    warnings: int = Field(default=0)
    suggestions: int = Field(default=0)


class SchemaValidationContext(BaseModel):
    """Which schema a validation ran against.

    `ValidationResult.metadata` was `dict[str, Any]`, written at exactly
    one site with two keys and read at none. One of those keys,
    `total_issues`, was `len(errors) + len(warnings)` — a derivation
    from the result's own fields, stored beside them; it is a method on
    the result now. The other names the schema, which is a fact about
    the run and belongs in a field.

    Attributes:
        schema_name: The schema the data was validated against.
    """

    # `extra="forbid"`, because the field this replaced was a bag and
    # callers had filled it with whatever they liked. Ignoring an
    # unrecognised key would silently drop it — which is exactly what
    # happened to three CLI test fixtures passing `files_validated` and
    # friends into a context that declares one field. A caller writing
    # somewhere that is not read should hear about it.
    model_config = ConfigDict(frozen=True, extra="forbid")

    schema_name: str = Field(default="")


class ValidationResult(BaseModel):
    """Result of MIRI compliance validation.

    Provides structured validation results with automatic validation
    and helpful methods for result processing.
    """

    is_compliant: bool = Field(
        ..., description="Whether the project passes MIRI compliance validation"
    )
    compliance_level: str = Field(
        ...,
        description="Level of MIRI compliance achieved",
        pattern="^(none|minimal|basic|partial|full|enhanced|metadata-only|schema-only|examples-only)$",
    )
    errors: list[str] = Field(
        default_factory=list, description="List of validation errors that must be fixed"
    )
    warnings: list[str] = Field(
        default_factory=list,
        description="List of validation warnings that should be addressed",
    )
    suggestions: list[str] = Field(
        default_factory=list, description="List of suggestions for improving compliance"
    )

    def error_messages(self) -> tuple[str, ...]:
        """This result's errors, as an immutable copy.

        A tuple rather than the list: a caller handed the list can append
        to it, and handing out an immutable copy makes that impossible
        rather than discouraged.

        Returns:
            The error messages, in the order recorded.
        """
        return tuple(self.errors)

    def warning_messages(self) -> tuple[str, ...]:
        """This result's warnings, as an immutable copy.

        Returns:
            The warning messages, in the order recorded.
        """
        return tuple(self.warnings)

    def labelled(
        self, source: str, *, errors_as_warnings: bool = False
    ) -> LabelledMessages:
        """This result's messages, each prefixed with where it came from.

        Callers were doing this by hand: three loops over `errors`,
        `warnings` and `suggestions`, prefixing each with a filename and
        folding them into their own lists. It was written twice in
        `validator.py`, and the two copies had already diverged — one
        put schema errors into the caller's errors, the other into its
        warnings, because an optional file's schema failure is not fatal.

        That divergence was correct and invisible. Making it a named
        argument puts it in the signature where a reader meets it,
        instead of in the difference between two blocks forty lines
        apart.

        Args:
            source: What produced these messages — a filename, usually.
            errors_as_warnings: Downgrade errors to warnings, for a
                source whose failure is not fatal.

        Returns:
            The labelled messages. Suggestions always arrive as
            warnings: they are advice, and no caller has ever wanted
            them separately.
        """
        labelled_errors = [f"{source}: {message}" for message in self.errors]
        labelled_warnings = [f"{source}: {message}" for message in self.warnings]
        labelled_warnings.extend(
            f"{source} suggestion: {message}" for message in self.suggestions
        )
        if errors_as_warnings:
            return LabelledMessages(
                errors=[], warnings=labelled_errors + labelled_warnings
            )
        return LabelledMessages(errors=labelled_errors, warnings=labelled_warnings)

    def message_groups(self) -> list[MessageGroup]:
        """This result's messages grouped by severity, empties omitted.

        The renderer was running the same block three times: test the
        list, print a heading with its count, then enumerate it from 1.
        Which severities exist and what order they come in are
        properties of the result, not of a report, so they live here.
        Skipping the empty ones is part of that — otherwise a clean run
        prints three headings over nothing.

        Returns:
            The non-empty groups, most severe first.
        """
        by_severity = {
            MessageSeverity.ERRORS: self.errors,
            MessageSeverity.WARNINGS: self.warnings,
            MessageSeverity.SUGGESTIONS: self.suggestions,
        }
        return [
            MessageGroup(severity=severity, messages=list(by_severity[severity]))
            for severity in MessageSeverity
            if by_severity[severity]
        ]

    metadata: SchemaValidationContext | None = Field(
        default=None, description="Which schema produced this result, when one did"
    )
    # Declared rather than stashed under `metadata["file_path"]`, which
    # was the only write into that bag and had no reader anywhere — a
    # value with no home, so nothing could find it to use it.
    file_path: str = Field(
        default="", description="The file this result is about, when it is about one"
    )

    # @validator("compliance_level")
    def validate_compliance_level(cls, v: str) -> str:
        """Validate compliance level is a known value."""
        valid_levels = {
            "none",
            "minimal",
            "basic",
            "partial",
            "full",
            "enhanced",
            "metadata-only",
            "schema-only",
            "examples-only",
        }
        if v not in valid_levels:
            raise ValueError(
                f"Invalid compliance level: {v}. Must be one of: {valid_levels}"
            )
        return v

    @model_validator(mode="after")
    def validate_compliance_consistency(self) -> ValidationResult:
        """A result cannot claim compliance while listing errors.

        This stood here with `# @validator("is_compliant")` commented
        out above it, so pydantic never called it and it was a plain
        method nothing invoked — the guarantee was written and not
        enforced. Every one of the eighteen construction sites derives
        `is_compliant` from `errors` (`not errors`, `len(errors) == 0`,
        or a literal False), so enabling it rejects nothing the codebase
        does today; it stops the next caller that sets the two
        independently.

        Returns:
            This result.

        Raises:
            ValueError: When a compliant result carries errors.
        """
        if self.is_compliant and self.errors:
            raise ValueError("Cannot be compliant if there are errors")
        return self

    def counts(self) -> IssueCounts:
        """How many of each kind this result carries.

        `len(result.errors)`, `len(result.warnings)` and
        `len(result.suggestions)` were written out at six sites in
        `cli/validate.py` alone — three for the summary table and three
        again for the machine payload's summary.

        Returns:
            The three counts.
        """
        return IssueCounts(
            errors=len(self.errors),
            warnings=len(self.warnings),
            suggestions=len(self.suggestions),
        )

    @property
    def has_issues(self) -> bool:
        """Check if there are any errors or warnings."""
        return bool(self.errors or self.warnings)

    @property
    def total_issues(self) -> int:
        """Get total count of errors and warnings.

        `schema_loader` stored this same expression into
        `metadata["total_issues"]` — a second copy of a value this
        model already computed, ninety lines above in the same class.
        The bag is a typed field now, and this is the one answer.
        """
        return len(self.errors) + len(self.warnings)

    @property
    def is_perfect(self) -> bool:
        """Check if validation passed with no issues at all."""
        return self.is_compliant and not self.has_issues

    def add_error(self, message: str) -> None:
        """Add an error message and mark as non-compliant."""
        self.errors.append(message)
        self.is_compliant = False

    def add_warning(self, message: str) -> None:
        """Add a warning message."""
        self.warnings.append(message)

    def add_suggestion(self, message: str) -> None:
        """Add a suggestion message."""
        self.suggestions.append(message)

    model_config = ConfigDict(
        validate_assignment=True,
        extra="forbid",
        json_schema_extra={
            "example": {
                "is_compliant": True,
                "compliance_level": "partial",
                "errors": [],
                "warnings": ["Missing optional documentation"],
                "suggestions": ["Consider adding more examples"],
                "metadata": {"analysis_duration": 1.23},
            }
        },
    )
