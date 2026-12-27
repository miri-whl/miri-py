"""`analyze-code` as producer-server tools: `plan_analyze_code`, and `analyze_code` behind its token.

The analysis runs project code: its miri row builds the project, and
pyroma builds a source folder to read it, so either runs the project's
`setup.py` or build backend (`service/plan.py`). It was a read-only tool
that needed no token until that was measured. Now `plan_analyze_code`
returns what `miri analyze-code --dry-run --json` prints with a confirm
token, and `analyze_code` prepares again through the same function and
runs only when the token holds (`core.mcp.confirm`).
"""

from __future__ import annotations

from pathlib import Path
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field

from ...core.json_types import JsonObject
from ...core.mcp import background
from ...core.mcp.arguments import Confirm, Project
from ...core.mcp.confirm import GatedTool, confirmable, confirmed
from ...core.mcp.workspace import WORKSPACE_ROOT, Workspace
from . import (
    DEFAULT_TOOL_TIMEOUT_SECONDS,
    AnalyzePayload,
    AnalyzePlan,
    QualityTool,
    plan_analysis,
)
from . import analyze_code as run_analysis

Tools = Annotated[
    list[QualityTool] | None,
    Field(description="The tools to run; every available one when left out."),
]


IncludeMiri = Annotated[
    bool,
    Field(
        description="Add miri's own deprecated row, which builds the project "
        "to read it."
    ),
]


Timeout = Annotated[int, Field(description="Seconds each tool is given.", gt=0)]


class AnalyzeArguments(BaseModel):
    """What a plan_analyze_code token binds.

    Attributes:
        path: The package folder.
        tools: The tools asked for, by name; empty for every tool.
        include_miri: Whether the miri row runs.
        timeout: Seconds each tool is given.
    """

    model_config = ConfigDict(frozen=True)

    path: str
    tools: list[str]
    include_miri: bool
    timeout: int


def _analysis(
    workspace: Workspace,
    path: str,
    tools: list[QualityTool] | None,
    include_miri: bool,
    timeout: int,
) -> tuple[AnalyzePlan, AnalyzeArguments, Path]:
    """Prepare `analyze_code` from a tool's arguments.

    Args:
        workspace: The project.
        path: The package folder, relative to it.
        tools: Which tools to run; every one when None.
        include_miri: Whether the miri row runs.
        timeout: Seconds each tool is given.

    Returns:
        The plan, the arguments a token binds, and the folder the run reads.
    """
    package = workspace.path(path, "path")
    plan = plan_analysis(
        package, tools or (), include_miri=include_miri, timeout=timeout
    )
    arguments = AnalyzeArguments(
        path=path,
        tools=[tool.value for tool in tools or ()],
        include_miri=include_miri,
        timeout=timeout,
    )
    return plan, arguments, package


def plan_analyze_code(
    workspace: Workspace,
    path: Project = WORKSPACE_ROOT,
    tools: Tools = None,
    include_miri: IncludeMiri = True,
    timeout: Timeout = DEFAULT_TOOL_TIMEOUT_SECONDS,
) -> JsonObject:
    """Plan a code-quality analysis: the tools it would run, and which run project code.

    Returns what `miri analyze-code --dry-run --json` prints and the
    `confirm` token `analyze_code` needs. The miri row and pyroma run the
    project's own build code. Runs nothing.

    Args:
        workspace: The project the server serves.
        path: The package folder.
        tools: Which tools to run; every one when None.
        include_miri: Whether the miri row runs.
        timeout: Seconds each tool is given.

    Returns:
        The plan and its token.
    """
    plan, arguments, package = _analysis(workspace, path, tools, include_miri, timeout)
    return confirmable(GatedTool.ANALYZE_CODE, arguments, plan, (package,), workspace)


def analyze_code(
    workspace: Workspace,
    confirm: Confirm = "",
    path: Project = WORKSPACE_ROOT,
    tools: Tools = None,
    include_miri: IncludeMiri = True,
    timeout: Timeout = DEFAULT_TOOL_TIMEOUT_SECONDS,
) -> AnalyzePayload:
    """Run the code-quality tools exactly as plan_analyze_code described. Runs project code.

    Needs the token plan_analyze_code returned for the same arguments, and
    is refused when a file in the package changed since the plan. Returns
    the record `miri analyze-code --json` prints. Its average is a vendor
    metric, not a MIRI Standard score. A tool that is not installed is
    reported as not available, and a tool that did not run has no score.
    Refused with BUSY, the token unused, while a gated run is under way.

    Args:
        workspace: The project the server serves.
        confirm: The token from plan_analyze_code.
        path: The package folder, relative to the project.
        tools: Which tools to run; every one when None.
        include_miri: Whether the miri row runs.
        timeout: Seconds each tool is given.

    Returns:
        The analysis payload.
    """
    with background.BOARD.claim():
        plan, arguments, package = _analysis(
            workspace, path, tools, include_miri, timeout
        )
        confirmed(confirm, GatedTool.ANALYZE_CODE, arguments, plan, (package,))
        return run_analysis(
            package, tools or (), include_miri=include_miri, timeout=timeout
        )
