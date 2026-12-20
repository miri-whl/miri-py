"""The quick health check behind `miri check`."""

from __future__ import annotations

from enum import StrEnum
from pathlib import Path
from typing import Final

from pydantic import BaseModel, ConfigDict, Field

from miri_framework.cli.output import ErrorCode

from ....core.service import ServiceError
from ..engine.validator import MiriValidator, ValidationResult

ERROR_NO_SUCH_PATH: Final[str] = "no such path: {path}"


class CheckSeverity(StrEnum):
    """How much a quick-check finding matters."""

    ERROR = "error"
    WARNING = "warning"


class CheckPayload(BaseModel):
    """Machine payload for `miri check`.

    Attributes:
        command: The command that produced it.
        package_path: The path as the caller gave it.
        is_compliant: Whether the quick check found no errors.
        compliance_level: The level the package reaches.
        errors: What fails the check.
        warnings: What does not fail it but should be looked at.
    """

    model_config = ConfigDict(frozen=True)

    command: str = Field(default="check")
    package_path: str = Field(default="")
    is_compliant: bool = Field(default=False)
    compliance_level: str = Field(default="none")
    errors: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)

    @classmethod
    def of(cls, package_path: Path, result: ValidationResult) -> CheckPayload:
        """The payload for one quick check.

        Args:
            package_path: The path as the caller gave it.
            result: What the quick check found.

        Returns:
            The payload `miri check --json` publishes.
        """
        return cls(
            package_path=str(package_path),
            is_compliant=result.is_compliant,
            compliance_level=str(result.compliance_level),
            errors=list(result.error_messages()),
            warnings=list(result.warning_messages()),
        )

    def findings(self) -> list[tuple[CheckSeverity, str]]:
        """What a person should read, errors first.

        A quick check deliberately shows errors and warnings only;
        suggestions would be noise here.

        Returns:
            Each message with its severity, errors before warnings.
        """
        return [(CheckSeverity.ERROR, error) for error in self.errors] + [
            (CheckSeverity.WARNING, warning) for warning in self.warnings
        ]


def quick_check(package_path: Path) -> CheckPayload:
    """Check a project's structure and basic MIRI compliance, fast.

    A non-compliant project is a result, not an error: the payload says
    so, and the CLI decides what exit status that earns.

    Args:
        package_path: The project directory to check.

    Returns:
        The payload `miri check --json` publishes.

    Raises:
        ServiceError: USAGE_ERROR when the path does not exist.
    """
    if not package_path.exists():
        raise ServiceError(
            ErrorCode.USAGE_ERROR, ERROR_NO_SUCH_PATH.format(path=package_path)
        )
    result = MiriValidator().quick_check(package_path.resolve())
    return CheckPayload.of(package_path, result)
