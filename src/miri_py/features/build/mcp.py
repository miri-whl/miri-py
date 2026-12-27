"""`build` as producer-server tools: `plan_build`, and `build` behind its token.

`plan_build` returns what `miri build --dry-run --json` prints with a
confirm token; `build` prepares again through the same function and,
only when the token holds (`core.mcp.confirm`), starts the build in the
background and answers with the run's id (`core.mcp.background`).
"""

from __future__ import annotations

import logging
from collections.abc import Callable
from pathlib import Path
from typing import Annotated, Final

from pydantic import BaseModel, ConfigDict, Field

from ...core.json_types import JsonObject
from ...core.mcp import background
from ...core.mcp.arguments import (
    Confirm,
    ExpectedVersion,
    OutputDir,
    PreviousReleases,
    Project,
)
from ...core.mcp.background import LiveRun, RunStatus
from ...core.mcp.confirm import GatedTool, confirmable, confirmed
from ...core.mcp.workspace import WORKSPACE_ROOT, Workspace
from . import BuildJob, BuildPayload, NoteLevel

#: The command `build` mirrors, named in a failed run's suggestions.
COMMAND_NAME: Final[str] = "build"


_LOG = logging.getLogger(__name__)


ValidateFirst = Annotated[
    bool, Field(description="Validate first, and build nothing if it fails.")
]


Verify = Annotated[
    bool, Field(description="Score the built wheel and fail when a MUST fails.")
]


Attest = Annotated[
    bool,
    Field(
        description="Write a conformance receipt into the built wheel, "
        "rewriting it in place."
    ),
]


ApiGraph = Annotated[
    bool, Field(description="Also generate the withdrawn api-graph.json.")
]


GenerateMetadata = Annotated[
    bool, Field(description="Regenerate the metadata first, with build-time stamps.")
]


WheelOnly = Annotated[bool, Field(description="Build the wheel only, no sdist.")]


class BuildArguments(BaseModel):
    """What a plan_build token binds.

    Attributes:
        path: The project folder.
        output_dir: Where artifacts land.
        validate_first: Whether a failed validation aborts the build.
        verify: Whether a failed MUST ends the build.
        previous_releases: Prior wheels.
        attest: Whether to write a receipt into the wheel.
        api_graph: Whether to generate api-graph.json.
        generate_metadata: Whether to regenerate the metadata first.
        wheel_only: Whether to skip the sdist.
        expected_version: The asserted metadata version.
    """

    model_config = ConfigDict(frozen=True)

    path: str
    output_dir: str | None
    validate_first: bool
    verify: bool
    previous_releases: list[str]
    attest: bool
    api_graph: bool
    generate_metadata: bool
    wheel_only: bool
    expected_version: str


def _build(
    workspace: Workspace,
    path: str,
    output_dir: str | None,
    validate_first: bool,
    verify: bool,
    previous_releases: list[str] | None,
    attest: bool,
    api_graph: bool,
    generate_metadata: bool,
    wheel_only: bool,
    expected_version: str,
) -> tuple[BuildJob, BuildArguments, tuple[Path, ...]]:
    """Prepare `build` from a tool's arguments.

    Args:
        workspace: The project.
        path: The project folder, relative to it.
        output_dir: Where artifacts land, relative to it.
        validate_first: Whether a failed validation aborts the build.
        verify: Whether a failed MUST ends the build.
        previous_releases: Prior wheels, relative to it.
        attest: Whether to write a receipt into the wheel.
        api_graph: Whether to generate api-graph.json.
        generate_metadata: Whether to regenerate the metadata first.
        wheel_only: Whether to skip the sdist.
        expected_version: The asserted metadata version.

    Returns:
        The job, the arguments a token binds, and what the run reads.

    Raises:
        ServiceError: USAGE_ERROR when the plan writes where a symbolic
            link leads out of the project, VALIDATION when it writes
            into the judge or an installed package.
    """
    project = workspace.path(path, "path")
    releases = tuple(
        workspace.path(release, "previous_releases")
        for release in previous_releases or ()
    )
    job = BuildJob.prepare(
        project,
        workspace.path(output_dir, "output_dir", must_exist=False)
        if output_dir
        else None,
        validate_first=validate_first,
        verify=verify,
        previous_releases=releases,
        attest=attest,
        api_graph=api_graph,
        generate_metadata=generate_metadata,
        wheel_only=wheel_only,
        expected_version=expected_version,
    )
    arguments = BuildArguments(
        path=path,
        output_dir=output_dir,
        validate_first=validate_first,
        verify=verify,
        previous_releases=list(previous_releases or []),
        attest=attest,
        api_graph=api_graph,
        generate_metadata=generate_metadata,
        wheel_only=wheel_only,
        expected_version=expected_version,
    )
    # Before any token: a plan that would write out of the project, or
    # into the judge, is no plan.
    writes = job.build_plan.writes()
    workspace.refuse_writes_outside(writes)
    workspace.refuse_writes_into_judge(writes)
    return job, arguments, (project, *releases)


def plan_build(
    workspace: Workspace,
    path: Project = WORKSPACE_ROOT,
    output_dir: OutputDir = None,
    validate_first: ValidateFirst = False,
    verify: Verify = False,
    previous_releases: PreviousReleases = None,
    attest: Attest = False,
    api_graph: ApiGraph = False,
    generate_metadata: GenerateMetadata = True,
    wheel_only: WheelOnly = True,
    expected_version: ExpectedVersion = "",
) -> JsonObject:
    """Plan a MIRI-enhanced wheel build: the backend it runs and everything it writes.

    Returns what `miri build --dry-run --json` prints and the `confirm`
    token `build` needs. The build runs the project's own build backend,
    which is project code. Writes nothing and runs nothing.

    Args:
        workspace: The project the server serves.
        path: The project folder.
        output_dir: Where artifacts land.
        validate_first: Whether a failed validation aborts the build.
        verify: Whether a failed MUST ends the build.
        previous_releases: Prior wheels.
        attest: Whether to write a receipt into the wheel.
        api_graph: Whether to generate api-graph.json.
        generate_metadata: Whether to regenerate the metadata first.
        wheel_only: Whether to skip the sdist.
        expected_version: The asserted metadata version.

    Returns:
        The plan and its token.
    """
    job, arguments, inputs = _build(
        workspace,
        path,
        output_dir,
        validate_first,
        verify,
        previous_releases,
        attest,
        api_graph,
        generate_metadata,
        wheel_only,
        expected_version,
    )
    return confirmable(GatedTool.BUILD, arguments, job.plan(), inputs, workspace)


def build(
    workspace: Workspace,
    confirm: Confirm = "",
    path: Project = WORKSPACE_ROOT,
    output_dir: OutputDir = None,
    validate_first: ValidateFirst = False,
    verify: Verify = False,
    previous_releases: PreviousReleases = None,
    attest: Attest = False,
    api_graph: ApiGraph = False,
    generate_metadata: GenerateMetadata = True,
    wheel_only: WheelOnly = True,
    expected_version: ExpectedVersion = "",
) -> RunStatus:
    """Start building the wheel exactly as plan_build described. Runs project code; writes files.

    Needs the token plan_build returned for the same arguments, and is
    refused when a file in the project changed since the plan. Answers at
    once with the run's id: follow it with run_status, whose result, once
    the run has finished, is what `miri build --json` prints, and stop it
    with cancel_run. A failed verification keeps the wheel and the run
    fails with VERIFICATION_FAILED, naming the MUST checks that failed.
    Refused with BUSY, the token unused, while another gated run is under
    way.

    Args:
        workspace: The project the server serves.
        confirm: The token from plan_build.
        path: The project folder.
        output_dir: Where artifacts land.
        validate_first: Whether a failed validation aborts the build.
        verify: Whether a failed MUST ends the build.
        previous_releases: Prior wheels.
        attest: Whether to write a receipt into the wheel.
        api_graph: Whether to generate api-graph.json.
        generate_metadata: Whether to regenerate the metadata first.
        wheel_only: Whether to skip the sdist.
        expected_version: The asserted metadata version.

    Returns:
        The run's status as it starts.
    """
    board = background.BOARD
    with board.claim():
        job, arguments, inputs = _build(
            workspace,
            path,
            output_dir,
            validate_first,
            verify,
            previous_releases,
            attest,
            api_graph,
            generate_metadata,
            wheel_only,
            expected_version,
        )
        confirmed(confirm, GatedTool.BUILD, arguments, job.plan(), inputs)
        return board.start(
            GatedTool.BUILD, COMMAND_NAME, lambda live: _run_build(job, live)
        )


def _run_build(job: BuildJob, live: LiveRun) -> BuildPayload:
    """Carry a confirmed build out, on its run's thread.

    Args:
        job: The prepared build.
        live: The run, which takes its progress and its notes.

    Returns:
        What `miri build --json` prints.

    Raises:
        ServiceError: The build's verdict, when it failed.
    """
    run = job.run(progress=live)
    for note in run.notes:
        log: Callable[[str], None] = (
            _LOG.warning if note.level is NoteLevel.WARNING else _LOG.info
        )
        log(note.text)
        live.note(note.text)
    failure = run.failure()
    if failure is not None:
        raise failure
    return run.payload()
