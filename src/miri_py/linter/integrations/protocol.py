"""The interface every external tool integration already implements.

Four integrations — check-wheel-contents, twine, pyroma, pydistcheck —
each expose exactly `is_available`, `validate` and `install_instructions`,
and none of them declared that anywhere. A structural interface with no
name is one nothing can check, and the cost was concrete: the
`analyze-code` command called `run_analysis(...)` on all four, a method
none of them has, and every call was swallowed by `except Exception` into
`{"status": "error"}`. Four external-tool analyses reported failure
rather than running, which reads to a user as "the tool is not
installed".

Naming the interface is what lets a type checker say so.
"""

from __future__ import annotations

from enum import StrEnum
from pathlib import Path
from typing import Final, Protocol, runtime_checkable

from pydantic import BaseModel, ConfigDict, Field, JsonValue

# Keys the integrations agree on in the dict `validate` returns. They are
# a wire format read straight from subprocess output, which is why this
# reads them through a model rather than passing the dict onward.
RESULT_PASSED: Final[str] = "passed"
RESULT_AVAILABLE: Final[str] = "available"
RESULT_ERROR: Final[str] = "error"
RESULT_ISSUES: Final[str] = "issues"
RESULT_SCORE: Final[str] = "score"

# pyroma rates a package out of ten; every consumer here works in
# percent, and reading its raw score as a percentage silently reported a
# perfect package as a 10.
PYROMA_SCORE_MAX: Final[float] = 10.0
PERCENT_MAX: Final[float] = 100.0


class ToolStatus(StrEnum):
    """What became of one tool's run.

    The wire values are the ones `analyze-code` already publishes.
    `UNAVAILABLE` reads `not_available` rather than the tidier
    `unavailable` because five call sites in that command emit it and it
    is in output people already parse — a second spelling of one concept
    is what this enum exists to prevent, and inventing one here while
    naming the vocabulary would have been the same mistake twice.
    """

    COMPLETED = "completed"
    UNAVAILABLE = "not_available"
    TIMEOUT = "timeout"
    ERROR = "error"


@runtime_checkable
class ExternalTool(Protocol):
    """An external validation tool this package can shell out to.

    Structural: the four integrations already satisfy it without
    inheriting anything.
    """

    def is_available(self) -> bool:
        """Whether the tool is installed and runnable.

        Returns:
            True when the executable is on PATH.
        """
        ...

    def validate(self, wheel_path: Path) -> dict[str, JsonValue]:
        """Run the tool against one wheel.

        Args:
            wheel_path: The wheel to validate.

        Returns:
            The tool's raw result. A subprocess boundary, so a JSON
            document rather than a model — but JSON, not anything.
        """
        ...

    def install_instructions(self) -> str:
        """How a user installs the tool.

        Returns:
            A one-line instruction.
        """
        ...


class ToolOutcome(BaseModel):
    """One tool's run, normalised across the four integrations.

    Attributes:
        status: Whether the tool ran, was missing, or failed.
        score: Quality score in percent. Tools that only report pass or
            fail score 100 or 0; pyroma's rating out of ten is scaled.
        issues: What the tool complained about.
        error: Why it could not run, when it could not.
    """

    model_config = ConfigDict(frozen=True)

    status: ToolStatus = Field(default=ToolStatus.ERROR)
    score: float = Field(default=0.0, ge=0.0, le=PERCENT_MAX)
    issues: list[str] = Field(default_factory=list)
    error: str = Field(default="")

    @classmethod
    def unavailable(cls, tool: ExternalTool) -> ToolOutcome:
        """The outcome for a tool that is not installed.

        Args:
            tool: The integration that cannot run.

        Returns:
            An outcome naming how to install it.
        """
        return cls(status=ToolStatus.UNAVAILABLE, error=tool.install_instructions())

    @classmethod
    def failed(cls, error: Exception) -> ToolOutcome:
        """The outcome for a tool that raised.

        Args:
            error: What went wrong.

        Returns:
            An outcome carrying the reason.
        """
        return cls(status=ToolStatus.ERROR, error=str(error))

    @classmethod
    def of(cls, result: dict[str, JsonValue]) -> ToolOutcome:
        """Read one integration's raw result.

        Args:
            result: What `validate` returned.

        Returns:
            The normalised outcome.
        """
        if result.get(RESULT_AVAILABLE) is False:
            return cls(
                status=ToolStatus.UNAVAILABLE,
                error=str(result.get(RESULT_ERROR, "")),
            )

        raw_issues = result.get(RESULT_ISSUES) or []
        issues = [str(issue) for issue in raw_issues]
        passed = bool(result.get(RESULT_PASSED))

        return cls(
            status=ToolStatus.COMPLETED,
            score=cls._score_from(result, passed=passed),
            issues=issues,
            error=str(result.get(RESULT_ERROR, "")),
        )

    @staticmethod
    def _score_from(result: dict[str, JsonValue], *, passed: bool) -> float:
        """The tool's score in percent.

        Args:
            result: The raw result.
            passed: Whether the tool reported success.

        Returns:
            The score, scaled to percent.
        """
        raw = result.get(RESULT_SCORE)
        if isinstance(raw, int | float) and not isinstance(raw, bool):
            # Only pyroma reports one, and it rates out of ten.
            return min(float(raw) * (PERCENT_MAX / PYROMA_SCORE_MAX), PERCENT_MAX)
        return PERCENT_MAX if passed else 0.0

    def ran(self) -> bool:
        """Whether the tool actually produced a verdict.

        Returns:
            True only for a completed run.
        """
        return self.status is ToolStatus.COMPLETED

    def to_wire(self) -> dict[str, JsonValue]:
        """This outcome as a plain document.

        `score` appears only for a completed run: the summary averages
        whatever scores it finds, and a tool that never ran must not
        drag that average toward zero by scoring nothing as zero.

        Returns:
            The entry.
        """
        entry: dict[str, JsonValue] = {"status": str(self.status)}
        if self.ran():
            entry["score"] = self.score
            entry["issues"] = self.issues
        if self.error:
            entry["error"] = self.error
        return entry


def run_tool(tool: ExternalTool, wheel_path: Path) -> ToolOutcome:
    """Run one external tool and normalise what it reports.

    Args:
        tool: The integration to run.
        wheel_path: The wheel to validate.

    Returns:
        Its outcome. A tool that is not installed is reported as
        unavailable rather than as an error — the two are different
        answers, and collapsing them is what made four broken calls look
        like four missing tools.
    """
    if not tool.is_available():
        return ToolOutcome.unavailable(tool)
    try:
        return ToolOutcome.of(tool.validate(wheel_path))
    except Exception as error:  # subprocess boundary
        return ToolOutcome.failed(error)
