"""`analyze-code` as a producer-server tool, answered as its `--json`.

It runs the external code-quality tools on the project, which read its
source; it never writes into the project.
"""

from __future__ import annotations

from typing import Annotated

from pydantic import Field

from ...core.mcp.arguments import Project
from ...core.mcp.workspace import WORKSPACE_ROOT, Workspace
from . import DEFAULT_TOOL_TIMEOUT_SECONDS, AnalyzePayload, QualityTool
from . import analyze_code as run_analysis


def analyze_code(
    workspace: Workspace,
    path: Project = WORKSPACE_ROOT,
    tools: Annotated[
        list[QualityTool] | None,
        Field(description="The tools to run; every available one when left out."),
    ] = None,
    include_miri: Annotated[
        bool, Field(description="Add miri's own analysis to the tools' results.")
    ] = True,
    timeout: Annotated[
        int, Field(description="Seconds each tool is given.", gt=0)
    ] = DEFAULT_TOOL_TIMEOUT_SECONDS,
) -> AnalyzePayload:
    """Run the external code-quality tools on a project and collect their verdicts.

    Returns the record `miri analyze-code --json` prints. Its average is a
    vendor metric, not a MIRI Standard score. A tool that is not installed
    is reported as not available, and a tool that did not run has no score.

    Args:
        workspace: The project the server serves.
        path: The package folder, relative to the project.
        tools: Which tools to run; every one when None.
        include_miri: Whether to add miri's own analysis.
        timeout: Seconds each tool is given.

    Returns:
        The analysis payload.
    """
    return run_analysis(
        workspace.path(path, "path"),
        tools or (),
        include_miri=include_miri,
        timeout=timeout,
    )
