"""Code-quality analysis behind `miri analyze-code`.

Runs the external quality tools (pylint, mypy, ruff, bandit, radon and
the packaging checkers) over a package, plus miri's own analysis, and
returns one report. A tool that is missing or fails is recorded in the
report; only an analysis that could not run at all is an error.
"""

from __future__ import annotations

from collections.abc import Sequence
from pathlib import Path
from typing import Final

from pydantic import BaseModel, ConfigDict, Field, field_serializer

from miri_framework.cli.output import ErrorCode

from ....core.json_types import JsonObject
from ....core.service import ProgressSink, ServiceError
from ..engine.integrations import ToolStatus
from .code_quality import (
    DEFAULT_TOOL_TIMEOUT_SECONDS,
    CodeQualityAnalyzer,
    QualityTool,
)
from .plan import AnalyzePlan, plan_analysis
from .report import AnalysisReport

ERROR_ANALYSIS_FAILED: Final[str] = "analysis failed for {path}: {error}"


class AnalyzePayload(BaseModel):
    """Machine payload for `miri analyze-code`.

    `results` was `dict[str, Any]`, justified as a genuine boundary
    because "the tool results arrive as nested dicts from a dozen
    external programs with no shared shape". They do not arrive that
    way: `analyze_package` returns an `AnalysisReport`, whose
    `tool_results` is `SerializeAsAny[ToolReport]` precisely so each
    program's own subclass keeps its fields. The model existed and the
    handoff flattened it with `to_wire()` one line before the payload
    was built.

    Attributes:
        command: The command this payload answers for.
        package: The artifact analysed.
        tools_requested: Which tools the caller asked for.
        results: The analysis report.
    """

    model_config = ConfigDict(frozen=True)

    command: str = Field(default="analyze-code")
    package: str = Field(default="")
    tools_requested: list[str] = Field(default_factory=list)
    results: AnalysisReport = Field(default_factory=AnalysisReport)

    @field_serializer("results")
    def _publish_results(self, report: AnalysisReport) -> JsonObject:
        """Publish the report the way the command always has.

        The envelope dumps this payload without `exclude_none`, and
        `to_wire()` omits nulls — so the report must publish itself
        rather than being recursed into, or every unset tool field
        appears as a null it never used to.

        Args:
            report: The analysis report.

        Returns:
            The JSON-ready document, nulls omitted.
        """
        return report.to_wire()


def analyze_code(
    package_path: Path,
    tools: Sequence[QualityTool] = (),
    *,
    include_miri: bool = True,
    timeout: int = DEFAULT_TOOL_TIMEOUT_SECONDS,
    progress: ProgressSink | None = None,
) -> AnalyzePayload:
    """Run the quality tools over a package.

    Args:
        package_path: The package to analyse.
        tools: Which tools to run; every tool when empty.
        include_miri: Whether to add miri's own analysis.
        timeout: Seconds each tool is given.
        progress: Where to report each tool as it starts.

    Returns:
        The payload `miri analyze-code --json` publishes.

    Raises:
        ServiceError: ANALYSIS_FAILED when the analysis cannot run, so a
            caller can tell "analysed and found nothing" from "did not
            analyse" (MIRI-CLI-013).
    """
    try:
        report = CodeQualityAnalyzer().analyze_package(
            package_path=package_path,
            tools=tools,
            include_miri=include_miri,
            timeout=timeout,
            progress=progress,
        )
    except Exception as error:
        raise ServiceError(
            ErrorCode.ANALYSIS_FAILED,
            ERROR_ANALYSIS_FAILED.format(path=package_path, error=error),
        ) from error
    return AnalyzePayload(
        package=str(package_path),
        tools_requested=sorted(tool.value for tool in tools),
        results=report,
    )


__all__ = [
    "DEFAULT_TOOL_TIMEOUT_SECONDS",
    "AnalysisReport",
    "AnalyzePayload",
    "AnalyzePlan",
    "QualityTool",
    "ToolStatus",
    "analyze_code",
    "plan_analysis",
]
