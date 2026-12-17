"""What `score --execute` runs, and the consent it needs (phase 0.12.0, S3).

`--execute` runs the wheel's code with the caller's privileges, so a run
without consent is refused before anything starts. The consent itself
comes from the front: the CLI's `--yes`, `MIRI_EXECUTE=1` or a yes on a
terminal, and the MCP server's confirmation token. Both go through
`ExecutionConsent.require`, so there is one gate with two ways to open
it.

`plan_execution` names what a run would execute, read from the archive
without running anything: the package that is imported, the example
files that are run, and the checks that need it. That list is what a
person confirms and what a token binds.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Final

from pydantic import BaseModel, ConfigDict, Field

from miri_framework.cli.output import ErrorCode

from ..linter.checks import get_registry
from ..linter.checks.context import WheelContext
from ..linter.checks.models import Requirement
from .core import ServiceError

COMMAND_NAME: Final[str] = "score"
# The status a refused consent exits with: a usage problem, not a finding.
EXIT_NOT_CONFIRMED: Final[int] = 2
WARNING_EXECUTE: Final[str] = (
    "--execute will RUN CODE FROM {wheel} with your privileges, filesystem, "
    "and environment. The network block is best-effort and bypassable; use a "
    "disposable container for untrusted wheels."
)
ERROR_NO_CONSENT: Final[str] = (
    "refusing --execute without explicit consent: {how}. {warning}"
)


def execution_warning(wheel: Path) -> str:
    """What a person is told before the wheel's code runs.

    Args:
        wheel: The wheel whose code would run.

    Returns:
        The warning.
    """
    return WARNING_EXECUTE.format(wheel=wheel.name)


@dataclass(frozen=True)
class ExecutionConsent:
    """Whether the caller agreed to run the wheel's code, and how one agrees.

    Attributes:
        granted: Whether consent was given.
        how: How a caller gives it on this front, named in a refusal.
    """

    granted: bool = False
    how: str = ""

    def require(self, wheel: Path) -> None:
        """Refuse a run without consent.

        Args:
            wheel: The wheel whose code would run.

        Raises:
            ServiceError: EXECUTE_NOT_CONFIRMED (exit 2) when consent was
                not given.
        """
        if self.granted:
            return
        raise ServiceError(
            ErrorCode.EXECUTE_NOT_CONFIRMED,
            ERROR_NO_CONSENT.format(how=self.how, warning=execution_warning(wheel)),
            exit_code=EXIT_NOT_CONFIRMED,
        )


class ExecutionPlan(BaseModel):
    """What `score --execute` would run, for `--execute --dry-run`.

    Attributes:
        command: The command that produced it.
        dry_run: Always True: a plan runs nothing.
        wheel: The wheel, as the caller named it.
        package: The package the probes import.
        examples: The archive's example files a run executes, in order.
        checks: The checks that need execution, by id.
        warning: What a person is told before consenting.
    """

    model_config = ConfigDict(frozen=True)

    command: str = Field(default=COMMAND_NAME)
    dry_run: bool = Field(default=True)
    wheel: str = Field(default="")
    package: str = Field(default="")
    examples: list[str] = Field(default_factory=list)
    checks: list[str] = Field(default_factory=list)
    warning: str = Field(default="")


def plan_execution(wheel: Path) -> ExecutionPlan:
    """Name the code `--execute` would run, running none of it.

    Args:
        wheel: The wheel; the caller has checked it is a file.

    Returns:
        The plan.
    """
    context = WheelContext(wheel)
    checks = sorted(
        check.id
        for check in get_registry().active()
        if Requirement.EXECUTION in check.requirements
    )
    return ExecutionPlan(
        wheel=str(wheel),
        package=context.package_import_name,
        examples=sorted(context.discoverable_example_files),
        checks=checks,
        warning=execution_warning(wheel),
    )
