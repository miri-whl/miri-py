"""Project validation behind `miri validate` (the read half).

Checks that a project is laid out as the standard expects and that every
agent-metadata document on disk is schema-valid. Source-level and fast,
which is what makes it suitable for a pre-commit hook. It does not assess
checklist conformance: that needs a built wheel and `miri score`.

`--fix-auto` writes files, so it stays with the CLI until the gated
writes land behind this layer.
"""

from __future__ import annotations

from enum import StrEnum
from pathlib import Path
from typing import Final

from pydantic import BaseModel, ConfigDict, Field

from miri_framework.cli.output import ErrorCode

from ....core.service import NullProgressSink, ProgressSink, ServiceError
from ....core.validation_models import IssueCounts
from ..engine.validator import MiriValidator, ValidationResult

PROGRESS_RUNNING: Final[str] = "Running validation..."
PROGRESS_DONE: Final[str] = "✅ Validation completed"


class ValidationScope(StrEnum):
    """What a validation run covers.

    This four-way choice was carried as three booleans and spelled out
    three separate times: once as a nested conditional building the
    label, once as an if/elif choosing which validator method to call,
    and once more to repeat that choice when re-validating after fixes.
    Three copies of one decision, each free to disagree with the others.

    Attributes:
        label: How the scope is described to the reader.
    """

    label: str

    def __new__(cls, value: str, label: str) -> ValidationScope:
        """Build a member carrying its label.

        Args:
            value: The scope's name.
            label: How it is described to the reader.

        Returns:
            The member.
        """
        member = str.__new__(cls, value)
        member._value_ = value
        member.label = label
        return member

    METADATA = ("metadata", "metadata")
    SCHEMAS = ("schemas", "schemas")
    EXAMPLES = ("examples", "examples")
    PROJECT = ("project", "full project")

    @classmethod
    def chosen(
        cls,
        *,
        metadata_only: bool,
        schemas_only: bool,
        examples_only: bool,
    ) -> ValidationScope:
        """The scope the flags select.

        Args:
            metadata_only: Whether to validate metadata alone.
            schemas_only: Whether to validate schemas alone.
            examples_only: Whether to validate examples alone.

        Returns:
            The scope, defaulting to the whole project.
        """
        if metadata_only:
            return cls.METADATA
        if schemas_only:
            return cls.SCHEMAS
        if examples_only:
            return cls.EXAMPLES
        return cls.PROJECT

    def run(self, validator: MiriValidator, project_path: Path) -> ValidationResult:
        """Validate a project at this scope.

        Args:
            validator: The validator to run.
            project_path: The project to validate.

        Returns:
            What it found.
        """
        return {
            ValidationScope.METADATA: validator.validate_metadata,
            ValidationScope.SCHEMAS: validator.validate_schemas,
            ValidationScope.EXAMPLES: validator.validate_examples,
            ValidationScope.PROJECT: validator.validate_project,
        }[self](project_path)


class ValidationSummary(BaseModel):
    """Aggregate counts for a validation run."""

    model_config = ConfigDict(frozen=True)

    error_count: int = Field(default=0, ge=0)
    warning_count: int = Field(default=0, ge=0)
    suggestion_count: int = Field(default=0, ge=0)

    @classmethod
    def from_counts(cls, counts: IssueCounts) -> ValidationSummary:
        """The summary of a run's issue counts.

        Args:
            counts: How many issues the run found, by severity.

        Returns:
            The same counts under their published names.
        """
        return cls(
            error_count=counts.errors,
            warning_count=counts.warnings,
            suggestion_count=counts.suggestions,
        )


class ValidationPayload(BaseModel):
    """Machine payload for `miri validate`."""

    model_config = ConfigDict(frozen=True)

    command: str = Field(default="validate")
    scope: str = Field(default="full project")
    is_compliant: bool = Field(default=False)
    compliance_level: str = Field(default="none")
    errors: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
    suggestions: list[str] = Field(default_factory=list)
    summary: ValidationSummary = Field(default_factory=ValidationSummary)

    @classmethod
    def of(cls, result: ValidationResult, scope: str) -> ValidationPayload:
        """The payload for one validation run.

        Args:
            result: What `run_validation` found.
            scope: How the run's scope is described.

        Returns:
            The payload `miri validate --json` publishes.
        """
        return cls(
            scope=scope,
            is_compliant=result.is_compliant,
            compliance_level=str(result.compliance_level),
            errors=list(result.error_messages()),
            warnings=list(result.warning_messages()),
            suggestions=list(result.suggestions),
            summary=ValidationSummary.from_counts(result.counts()),
        )


def run_validation(
    project_path: Path,
    *,
    strict: bool = False,
    scope: ValidationScope = ValidationScope.PROJECT,
    progress: ProgressSink | None = None,
) -> ValidationResult:
    """Validate a project's layout and metadata.

    A non-compliant project is a result, not an error: the result says
    so, and the CLI decides what exit status that earns.

    Args:
        project_path: The project directory to validate.
        strict: Whether to apply the strict rules.
        scope: What the run covers.
        progress: Where to report the run.

    Returns:
        What the validator found.

    Raises:
        ServiceError: VALIDATION_ERROR when the validator itself fails.
    """
    sink = progress or NullProgressSink()
    task = sink.task(PROGRESS_RUNNING)
    try:
        result = scope.run(MiriValidator(strict=strict), project_path)
    except Exception as error:
        raise ServiceError(ErrorCode.VALIDATION_ERROR, str(error)) from error
    sink.update(task, description=PROGRESS_DONE)
    return result


def validate_project(
    project_path: Path,
    *,
    strict: bool = False,
    scope: ValidationScope = ValidationScope.PROJECT,
    progress: ProgressSink | None = None,
) -> ValidationPayload:
    """Validate a project and return what `miri validate --json` publishes.

    Args:
        project_path: The project directory to validate.
        strict: Whether to apply the strict rules.
        scope: What the run covers.
        progress: Where to report the run.

    Returns:
        The validation payload.

    Raises:
        ServiceError: VALIDATION_ERROR when the validator itself fails.
    """
    result = run_validation(project_path, strict=strict, scope=scope, progress=progress)
    return ValidationPayload.of(result, scope.label)
