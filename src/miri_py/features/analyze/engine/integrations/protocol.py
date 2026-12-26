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

import subprocess
from enum import StrEnum
from pathlib import Path
from typing import Final, Protocol, runtime_checkable

from pydantic import BaseModel, ConfigDict, Field

from .....core.json_types import JsonObject

# Keys the integrations agree on in the dict `validate` returns. They are
# a wire format read straight from subprocess output, which is why this
# reads them through a model rather than passing the dict onward.
RESULT_PASSED: Final[str] = "passed"
RESULT_AVAILABLE: Final[str] = "available"
RESULT_ERROR: Final[str] = "error"
RESULT_ISSUES: Final[str] = "issues"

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

    def validate(self, wheel_path: Path) -> ExternalToolResult:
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
    def of(cls, result: ExternalToolResult) -> ToolOutcome:
        """Read one integration's result.

        The four integrations returned `dict[str, Any]` and this read it
        back with five string keys, while `ExternalToolsValidator` did
        `ExternalToolResult.model_validate(...)` on the very same dict —
        so the shape was declared in one place and read by key in
        another. They return the model now.

        Args:
            result: What `validate` returned.

        Returns:
            The normalised outcome.
        """
        if not result.available:
            return cls(status=ToolStatus.UNAVAILABLE, error=result.error)
        # Available but no verdict: it timed out or could not be read.
        # This fell through to COMPLETED with `bool(None)` as the
        # verdict, so the report scored a tool that never finished 0.
        if not result.ran():
            return cls(status=ToolStatus.ERROR, error=result.error or result.reason)

        return cls(
            status=ToolStatus.COMPLETED,
            score=cls._score_from(result, passed=result.succeeded()),
            issues=list(result.issues),
            error=result.error,
        )

    @staticmethod
    def _score_from(result: ExternalToolResult, *, passed: bool) -> float:
        """The tool's score in percent.

        Args:
            result: The tool's result.
            passed: Whether the tool reported success.

        Returns:
            The score, scaled to percent.
        """
        if result.score is not None:
            # Only pyroma reports one, and it rates out of ten.
            return min(result.score * (PERCENT_MAX / PYROMA_SCORE_MAX), PERCENT_MAX)
        return PERCENT_MAX if passed else 0.0

    def ran(self) -> bool:
        """Whether the tool actually produced a verdict.

        Returns:
            True only for a completed run.
        """
        return self.status is ToolStatus.COMPLETED

    def to_wire(self) -> JsonObject:
        """This outcome as a plain document.

        Returns:
            The entry, with the keys the outcome earns and no others.
        """
        return ToolOutcomeEntry.of(self).as_document()


class ToolOutcomeEntry(BaseModel):
    """One tool's entry in the `analyze-code` report.

    A key is absent rather than null when the run did not earn it, which
    the three-key dict this replaces expressed by only assigning the key
    in the branch that earned it.

    Attributes:
        status: The run's status, always present.
        score: The score, for a completed run only. The summary averages
            whatever scores it finds, and a tool that never ran must not
            drag that average down by scoring nothing as zero.
        issues: What the tool complained about, for a completed run
            only.
        error: What went wrong, when something did.
    """

    model_config = ConfigDict(frozen=True)

    status: str = Field(default="")
    score: float | None = Field(default=None)
    issues: list[str] | None = Field(default=None)
    error: str | None = Field(default=None)

    @classmethod
    def of(cls, outcome: ToolOutcome) -> ToolOutcomeEntry:
        """The entry one outcome publishes.

        Args:
            outcome: The normalised outcome.

        Returns:
            The entry.
        """
        ran = outcome.ran()
        return cls(
            status=str(outcome.status),
            score=outcome.score if ran else None,
            issues=list(outcome.issues) if ran else None,
            error=outcome.error or None,
        )

    def as_document(self) -> JsonObject:
        """This entry as the report publishes it.

        Returns:
            The document, omitting every key the run did not earn.
        """
        document: JsonObject = self.model_dump(exclude_none=True)
        return document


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


# What the linter records for a tool that is not installed. Four call
# sites in `external_tools.py` built this same five-key dict by hand,
# differing only in the install hint.
REASON_NOT_INSTALLED: Final[str] = "Tool not installed"
REASON_TIMED_OUT: Final[str] = "Tool timed out"


class RawOutput(StrEnum):
    """Which raw output of a finished run a tool's result carries.

    The four integrations each copied their own, and the copies differ:
    twine names stdout `output` and drops stderr, and pyroma leaves
    `error` empty. The keys reach the linter's published `LinterReport`,
    so each tool keeps the shape it has always had; the member names it.
    """

    #: `stdout`, `stderr` and `returncode`, with stderr also as `error`:
    #: check-wheel-contents and pydistcheck.
    STREAMS = "streams"
    #: The same three, with `error` left empty: pyroma.
    STREAMS_WITHOUT_ERROR = "streams_without_error"
    #: stdout as `output`, stderr as `error`, and `returncode`: twine.
    OUTPUT = "output"


class ExternalToolResult(BaseModel):
    """One external tool's result, as the linter records it.

    Distinct from `ToolOutcome`, which normalises a run for the
    `analyze-code` report. This is the shape the linter's own layer
    stores and the console renders, and it is published in a
    `LinterReport` — so its field names are a contract.

    `passed` is three-valued on purpose: True and False are verdicts,
    and None means the tool was available but did not run. The console
    renders all three differently.

    `extra="allow"`: each tool adds its own keys — twine's and pyroma's
    stdout and returncode — and those reach the report.

    Attributes:
        passed: The verdict, or None when the tool did not run.
        available: Whether the tool could run at all.
        reason: Why it could not, when it could not — the long form,
            which the console renders.
        error: The short form of the same thing, which `ToolOutcome`
            reads. The two are different strings: pyroma sets `error` to
            "pyroma does not support wheel files" and `reason` to
            "pyroma only supports source distributions (.tar.gz) and
            directories". Declared rather than left as an extra, because
            two consumers were reading two different keys off one dict
            and only one of them was a declared field.
        suggestion: How to make it available.
        issues: What it complained about.
        score: The tool's own rating, for a tool that gives one (pyroma,
            out of ten). None when it gave none, which includes every
            run that did not finish. Was an extra written as
            `model_copy(update={"score": ...})` and read back with
            `model_extra.get("score")`, and a pyroma that timed out
            carried a rating of 0 it never gave.
    """

    model_config = ConfigDict(extra="allow")

    passed: bool | None = Field(default=None)
    available: bool = Field(default=True)
    reason: str = Field(default="")
    error: str = Field(default="")
    suggestion: str = Field(default="")
    issues: list[str] = Field(default_factory=list)
    score: int | None = Field(default=None)

    @classmethod
    def timed_out(cls, timeout_seconds: float) -> ExternalToolResult:
        """The result for a tool that ran past its wall clock.

        Four integrations built this by hand, each with the same two
        fields and the same message — and each naming its own timeout
        constant, three names across four files
        (`TOOL_TIMEOUT_SECONDS`, `CHECK_TIMEOUT_SECONDS`,
        `DEFAULT_TOOL_TIMEOUT`). The *values* genuinely differ per tool
        and still do; the caller passes its own. What was duplicated was
        the sentence, and a sentence spelled four times is four chances
        for three of them to stop matching.

        `passed` is None: the tool was available and reached no verdict,
        which is what None means on this model. It was False, so a tool
        that ran out of time counted as one that rejected the package,
        in the layer's pass rate and as a zero in `analyze-code`.

        Args:
            timeout_seconds: The limit that was exceeded.

        Returns:
            The record, carrying no verdict.
        """
        return cls(
            passed=None,
            reason=REASON_TIMED_OUT,
            error=REASON_TIMED_OUT,
            issues=[f"Validation timed out after {timeout_seconds} seconds"],
        )

    @classmethod
    def execution_failed(cls, error: BaseException | str) -> ExternalToolResult:
        """The result for a tool that could not be run at all.

        The other half of the same four-way duplication. No verdict,
        for the reason `timed_out` gives.

        Args:
            error: What went wrong launching or reading the tool.

        Returns:
            The record, with the same text in `reason` and `error` the
            four hand-built copies used, and no verdict.
        """
        detail = str(error)
        return cls(
            passed=None,
            reason=detail,
            error=detail,
            issues=[f"Tool execution failed: {detail}"],
        )

    @classmethod
    def not_installed(cls, install_hint: str) -> ExternalToolResult:
        """The result for a tool that is not on the machine.

        Args:
            install_hint: How to install it, e.g. "pip install twine".

        Returns:
            The record.
        """
        return cls(
            passed=None,
            available=False,
            reason=REASON_NOT_INSTALLED,
            suggestion=install_hint,
        )

    @classmethod
    def from_completed(
        cls,
        completed: subprocess.CompletedProcess[str],
        issues: list[str],
        *,
        verdict: bool | None = None,
        score: int | None = None,
        raw: RawOutput = RawOutput.STREAMS,
    ) -> ExternalToolResult:
        """The result for a tool that ran to the end.

        Args:
            completed: The finished run.
            issues: What the tool complained about, as its integration
                parsed them from the output.
            verdict: The verdict, for a tool whose exit status is not
                one (pyroma rates rather than fails). None reads the exit
                status: zero passes.
            score: The tool's own rating, for a tool that gives one.
            raw: Which raw output the result carries, and under which
                keys.

        Returns:
            The record, with the raw output as extras.
        """
        passed = completed.returncode == 0 if verdict is None else verdict
        match raw:
            case RawOutput.STREAMS:
                return cls(
                    passed=passed,
                    issues=issues,
                    score=score,
                    error=completed.stderr,
                    stdout=completed.stdout,
                    stderr=completed.stderr,
                    returncode=completed.returncode,
                )
            case RawOutput.STREAMS_WITHOUT_ERROR:
                return cls(
                    passed=passed,
                    issues=issues,
                    score=score,
                    stdout=completed.stdout,
                    stderr=completed.stderr,
                    returncode=completed.returncode,
                )
            case RawOutput.OUTPUT:
                return cls(
                    passed=passed,
                    issues=issues,
                    score=score,
                    output=completed.stdout,
                    error=completed.stderr,
                    returncode=completed.returncode,
                )

    def ran(self) -> bool:
        """Whether the tool produced a verdict.

        Returns:
            True only when it was available and reached a conclusion.
        """
        return self.available and self.passed is not None

    def succeeded(self) -> bool:
        """Whether the tool ran and returned a passing verdict.

        Returns:
            True only for an available tool that reached a verdict and
            the verdict was pass. `passed is None` — available but not
            run — is not a pass.
        """
        return self.ran() and bool(self.passed)

    def failed(self) -> bool:
        """Whether the tool ran and rejected the package.

        Returns:
            True for an available tool that reported a failure.
        """
        return self.ran() and self.passed is False
