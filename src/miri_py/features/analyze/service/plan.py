"""What `miri analyze-code` would run, and which of it is the project's code.

The dry run and the producer server's `plan_analyze_code` both answer with
this plan, and the run takes its tools from the same selection
(`QualityTool.selected`), so what was shown is what runs.

Two parts of an analysis run the project's own build code. The
deprecated miri row builds the project with `pip wheel`, and pyroma reads
a source folder by running its build. Both were measured on a project
whose `setup.py` writes a marker file: each left the marker, and no other
tool did. That is untrusted code with the caller's privileges (MIRI-CLI-040),
so the command is marked destructive and the server gates it.
"""

from __future__ import annotations

from collections.abc import Sequence
from pathlib import Path
from typing import Final

from pydantic import BaseModel, ConfigDict, Field

from .code_quality import DEFAULT_TOOL_TIMEOUT_SECONDS, MIRI_TOOL_NAME, QualityTool

#: The rows that run the project's build code, as the report names them.
RUNS_PROJECT_CODE: Final[frozenset[str]] = frozenset(
    {MIRI_TOOL_NAME, QualityTool.PYROMA.value}
)
WARNING_RUNS_PROJECT_CODE: Final[str] = (
    "these rows run the project's own build code (its setup.py or build "
    "backend) with your privileges: {rows}. Analyse only a project you trust"
)
WARNING_READS_ONLY: Final[str] = (
    "none of these tools builds the project; they read its source"
)
LIST_SEPARATOR: Final[str] = ", "


class AnalyzePlan(BaseModel):
    """What an analysis would run, having run nothing.

    Attributes:
        command: The command this plan is for.
        dry_run: Always true: nothing ran.
        package: The package folder.
        tools: The tools that would run, in the order they run.
        include_miri: Whether the deprecated miri row would run.
        timeout: Seconds each tool would be given.
        runs_project_code: The rows that would run the project's build
            code, a subset of `tools` plus `miri`.
        warning: What that means, in a sentence.
    """

    model_config = ConfigDict(frozen=True)

    command: str = Field(default="analyze-code")
    dry_run: bool = Field(default=True)
    package: str
    tools: list[str]
    include_miri: bool
    timeout: int
    runs_project_code: list[str]
    warning: str


def plan_analysis(
    package_path: Path,
    tools: Sequence[QualityTool] = (),
    *,
    include_miri: bool = True,
    timeout: int = DEFAULT_TOOL_TIMEOUT_SECONDS,
) -> AnalyzePlan:
    """What `analyze_code` would run with these arguments.

    Args:
        package_path: The package to analyse.
        tools: Which tools to run; every tool when empty.
        include_miri: Whether to add the miri row.
        timeout: Seconds each tool is given.

    Returns:
        The plan.
    """
    selected = [tool.value for tool in QualityTool.selected(tools)]
    rows = [*selected, MIRI_TOOL_NAME] if include_miri else selected
    running = [row for row in rows if row in RUNS_PROJECT_CODE]
    return AnalyzePlan(
        package=str(package_path),
        tools=selected,
        include_miri=include_miri,
        timeout=timeout,
        runs_project_code=running,
        warning=(
            WARNING_RUNS_PROJECT_CODE.format(rows=LIST_SEPARATOR.join(running))
            if running
            else WARNING_READS_ONLY
        ),
    )
