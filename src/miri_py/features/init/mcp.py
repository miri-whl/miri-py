"""`init` as producer-server tools: `plan_init`, and `init` behind its token.

`plan_init` returns what `miri init --dry-run --json` prints with a
confirm token; `init` prepares again through the same function and writes
only when the token holds for these arguments and the plan as it is now
(`core.mcp.confirm`).
"""

from __future__ import annotations

from pathlib import Path
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field

from ...core.json_types import JsonObject
from ...core.mcp import background
from ...core.mcp.arguments import Confirm, ExpectedVersion, Project
from ...core.mcp.confirm import GatedTool, confirmable, confirmed
from ...core.mcp.workspace import WORKSPACE_ROOT, Workspace
from . import InitJob, InitPayload

Template = Annotated[
    str, Field(description="The project template: basic, advanced or sdk.")
]


Force = Annotated[
    bool,
    Field(description="Overwrite existing MIRI configuration and scaffold files."),
]


class InitArguments(BaseModel):
    """What a plan_init token binds.

    Attributes:
        path: The project folder.
        template: The template.
        force: Whether to overwrite.
        expected_version: The asserted metadata version.
    """

    model_config = ConfigDict(frozen=True)

    path: str
    template: str
    force: bool
    expected_version: str


def _init(
    workspace: Workspace, path: str, template: str, force: bool, expected_version: str
) -> tuple[InitJob, InitArguments, tuple[Path, ...]]:
    """Prepare `init` from a tool's arguments.

    Args:
        workspace: The project.
        path: The project folder, relative to it.
        template: The template.
        force: Whether to overwrite.
        expected_version: The asserted metadata version.

    Returns:
        The job, the arguments a token binds, and what the run reads.

    Raises:
        ServiceError: USAGE_ERROR when the plan writes where a symbolic
            link leads out of the project, VALIDATION when it writes
            into the judge or an installed package.
    """
    project = workspace.path(path, "path")
    job = InitJob.prepare(
        project,
        template,
        force=force,
        expected_version=expected_version,
    )
    arguments = InitArguments(
        path=path,
        template=template,
        force=force,
        expected_version=expected_version,
    )
    # Before any token: a plan that would write out of the project, or
    # into the judge, is no plan.
    writes = job.plan().writes()
    workspace.refuse_writes_outside(writes)
    workspace.refuse_writes_into_judge(writes)
    return job, arguments, (project,)


def plan_init(
    workspace: Workspace,
    path: Project = WORKSPACE_ROOT,
    template: Template = "",
    force: Force = False,
    expected_version: ExpectedVersion = "",
) -> JsonObject:
    """Plan setting the project up for MIRI: every directory and file init would touch.

    Returns what `miri init --dry-run --json` prints, each entry with its
    action (create, overwrite, update, append, keep), and the `confirm`
    token `init` needs to carry it out. Writes nothing.

    Args:
        workspace: The project the server serves.
        path: The project folder.
        template: The template.
        force: Whether to overwrite existing files.
        expected_version: The asserted metadata version.

    Returns:
        The plan and its token.
    """
    job, arguments, inputs = _init(workspace, path, template, force, expected_version)
    return confirmable(GatedTool.INIT, arguments, job.plan(), inputs, workspace)


def init(
    workspace: Workspace,
    confirm: Confirm = "",
    path: Project = WORKSPACE_ROOT,
    template: Template = "",
    force: Force = False,
    expected_version: ExpectedVersion = "",
) -> InitPayload:
    """Set the project up for MIRI, exactly as plan_init described. Writes files.

    Needs the token plan_init returned for the same arguments. Refused,
    with nothing written, when the token is missing, lapsed, used, or for
    other arguments, or when the plan, or a file in the project, changed
    since it was made. Refused
    with BUSY, the token unused, while a gated run is under way.

    Args:
        workspace: The project the server serves.
        confirm: The token from plan_init.
        path: The project folder.
        template: The template.
        force: Whether to overwrite existing files.
        expected_version: The asserted metadata version.

    Returns:
        What `miri init --json` prints.
    """
    with background.BOARD.claim():
        job, arguments, inputs = _init(
            workspace, path, template, force, expected_version
        )
        confirmed(confirm, GatedTool.INIT, arguments, job.plan(), inputs)
        return job.run()
