"""`generate` as producer-server tools: `plan_generate`, and `generate` behind its token.

`plan_generate` returns what `miri generate --dry-run --json` prints with
a confirm token; `generate` prepares again through the same function and
writes only when the token holds (`core.mcp.confirm`).
"""

from __future__ import annotations

from pathlib import Path

from pydantic import BaseModel, ConfigDict

from ...core.json_types import JsonObject
from ...core.mcp import background
from ...core.mcp.arguments import Confirm, ExpectedVersion, OutputDir, Project
from ...core.mcp.confirm import GatedTool, confirmable, confirmed
from ...core.mcp.workspace import WORKSPACE_ROOT, Workspace
from . import GenerateJob, GeneratePayload


class GenerateArguments(BaseModel):
    """What a plan_generate token binds.

    Attributes:
        path: The project folder.
        output_dir: Where the metadata lands.
        expected_version: The asserted metadata version.
    """

    model_config = ConfigDict(frozen=True)

    path: str
    output_dir: str | None
    expected_version: str


def _generate(
    workspace: Workspace, path: str, output_dir: str | None, expected_version: str
) -> tuple[GenerateJob, GenerateArguments, tuple[Path, ...]]:
    """Prepare `generate` from a tool's arguments.

    Args:
        workspace: The project.
        path: The project folder, relative to it.
        output_dir: Where the metadata lands, relative to it.
        expected_version: The asserted metadata version.

    Returns:
        The job, the arguments a token binds, and what the run reads.

    Raises:
        ServiceError: USAGE_ERROR when the plan writes where a symbolic
            link leads out of the project, VALIDATION when it writes
            into the judge or an installed package.
    """
    project = workspace.path(path, "path")
    job = GenerateJob.prepare(
        project,
        workspace.path(output_dir, "output_dir", must_exist=False)
        if output_dir
        else None,
        expected_version=expected_version,
    )
    arguments = GenerateArguments(
        path=path,
        output_dir=output_dir,
        expected_version=expected_version,
    )
    # Before any token: a plan that would write out of the project, or
    # into the judge, is no plan.
    writes = job.plan().writes()
    workspace.refuse_writes_outside(writes)
    workspace.refuse_writes_into_judge(writes)
    return job, arguments, (project,)


def plan_generate(
    workspace: Workspace,
    path: Project = WORKSPACE_ROOT,
    output_dir: OutputDir = None,
    expected_version: ExpectedVersion = "",
) -> JsonObject:
    """Plan regenerating the agent metadata: every document it would write or remove.

    Returns what `miri generate --dry-run --json` prints and the `confirm`
    token `generate` needs. Writes nothing.

    Args:
        workspace: The project the server serves.
        path: The project folder.
        output_dir: Where the metadata lands.
        expected_version: The asserted metadata version.

    Returns:
        The plan and its token.
    """
    job, arguments, inputs = _generate(workspace, path, output_dir, expected_version)
    return confirmable(GatedTool.GENERATE, arguments, job.plan(), inputs, workspace)


def generate(
    workspace: Workspace,
    confirm: Confirm = "",
    path: Project = WORKSPACE_ROOT,
    output_dir: OutputDir = None,
    expected_version: ExpectedVersion = "",
) -> GeneratePayload:
    """Regenerate the agent metadata, exactly as plan_generate described. Writes files.

    Needs the token plan_generate returned for the same arguments, and is
    refused when a file in the project changed since the plan. A
    failed document is reported with GENERATION_FAILED, naming what was
    written and what failed. Refused with BUSY, the token unused, while a
    gated run is under way.

    Args:
        workspace: The project the server serves.
        confirm: The token from plan_generate.
        path: The project folder.
        output_dir: Where the metadata lands.
        expected_version: The asserted metadata version.

    Returns:
        What `miri generate --json` prints.
    """
    with background.BOARD.claim():
        job, arguments, inputs = _generate(
            workspace, path, output_dir, expected_version
        )
        confirmed(confirm, GatedTool.GENERATE, arguments, job.plan(), inputs)
        return job.run()
