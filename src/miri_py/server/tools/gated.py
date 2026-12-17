"""The tools that write into the project or run its code, each behind its plan (M4).

Each pair mirrors one command. The plan tool returns the document the
command prints with `--dry-run --json`, plus a `confirm` token; the
gated tool takes the same arguments and that token, prepares again, and
runs only when the token holds for this tool, these arguments and the
plan as it is now (`server.confirm`). A plan tool and its gated tool
prepare through the same function here, so the run confirmed is the run
planned.

`build` and `score_execute` run in this call; following them in the
background is M5.
"""

from __future__ import annotations

import logging
from collections.abc import Callable
from pathlib import Path
from typing import Annotated, Final

from pydantic import BaseModel, Field

from miri_framework.cli.output import build_success_envelope

from ...core.json_types import JsonObject
from ...linter.checks.constants import (
    DEFAULT_HEALTH_PROFILE,
    HEALTH_METHOD_WEIGHTED_LINEAR,
)
from ...service.build_job import BuildJob, BuildPayload, NoteLevel
from ...service.execution import ExecutionConsent, plan_execution
from ...service.generate import GenerateJob, GeneratePayload
from ...service.init import InitJob, InitPayload
from ...service.score import score_wheel
from ..confirm import CONFIRMER, GatedTool
from ..workspace import WORKSPACE_ROOT, Workspace
from .arguments import (
    BuildArguments,
    GenerateArguments,
    InitArguments,
    ScoreExecuteArguments,
)
from .reads import (
    CompareTo,
    Method,
    Network,
    PreviousReleases,
    Profile,
    Project,
    Wheel,
    score_arguments,
)

_LOG = logging.getLogger(__name__)

#: How the server's consent is given, named if the gate refuses anyway.
TOKEN_CONSENT: Final[str] = "a confirm token from plan_score_execute"

Confirm = Annotated[
    str,
    Field(
        description="The confirm token the matching plan tool returned for these "
        "same arguments. Show the person the plan first; pass the token only once "
        "they agree."
    ),
]
ExpectedVersion = Annotated[
    str,
    Field(
        description="The metadata version you believe is on disk; the call is "
        "refused with CONFLICT if it moved. Empty to skip the check."
    ),
]
Template = Annotated[
    str, Field(description="The project template: basic, advanced or sdk.")
]
Force = Annotated[
    bool,
    Field(description="Overwrite existing MIRI configuration and scaffold files."),
]
OutputDir = Annotated[
    str | None,
    Field(description="Where the output lands, relative to the project."),
]


def _confirmable(
    tool: GatedTool, arguments: BaseModel, payload: BaseModel
) -> JsonObject:
    """The command's dry-run document, with the token for its gated tool.

    Args:
        tool: The gated tool the token is for.
        arguments: What the plan was made from.
        payload: The dry run.

    Returns:
        The document, with `confirm` and `confirm_expires_utc` beside it.
    """
    confirmation = CONFIRMER.issue(
        tool, arguments.model_dump(mode="json"), payload.model_dump(mode="json")
    )
    return {**build_success_envelope(payload), **confirmation.model_dump()}


def _confirmed(
    confirm: str, tool: GatedTool, arguments: BaseModel, plan: BaseModel
) -> None:
    """Accept the token for this run, or refuse before anything happens.

    Args:
        confirm: The token.
        tool: The gated tool being called.
        arguments: What it was called with.
        plan: What it would do now.
    """
    CONFIRMER.check(
        confirm,
        tool,
        arguments.model_dump(mode="json"),
        plan.model_dump(mode="json"),
    )


# --- init ---


def _init(
    workspace: Workspace, path: str, template: str, force: bool, expected_version: str
) -> tuple[InitJob, InitArguments]:
    """Prepare `init` from a tool's arguments.

    Args:
        workspace: The project.
        path: The project folder, relative to it.
        template: The template.
        force: Whether to overwrite.
        expected_version: The asserted metadata version.

    Returns:
        The job, and the arguments a token binds.
    """
    job = InitJob.prepare(
        workspace.path(path, "path"),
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
    return job, arguments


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
    job, arguments = _init(workspace, path, template, force, expected_version)
    return _confirmable(GatedTool.INIT, arguments, job.plan())


def init(
    workspace: Workspace,
    confirm: Confirm,
    path: Project = WORKSPACE_ROOT,
    template: Template = "",
    force: Force = False,
    expected_version: ExpectedVersion = "",
) -> InitPayload:
    """Set the project up for MIRI, exactly as plan_init described. Writes files.

    Needs the token plan_init returned for the same arguments. Refused,
    with nothing written, when the token is missing, lapsed, used, or for
    other arguments, or when the project changed since the plan.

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
    job, arguments = _init(workspace, path, template, force, expected_version)
    _confirmed(confirm, GatedTool.INIT, arguments, job.plan())
    return job.run()


# --- generate ---


def _generate(
    workspace: Workspace, path: str, output_dir: str | None, expected_version: str
) -> tuple[GenerateJob, GenerateArguments]:
    """Prepare `generate` from a tool's arguments.

    Args:
        workspace: The project.
        path: The project folder, relative to it.
        output_dir: Where the metadata lands, relative to it.
        expected_version: The asserted metadata version.

    Returns:
        The job, and the arguments a token binds.
    """
    job = GenerateJob.prepare(
        workspace.path(path, "path"),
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
    return job, arguments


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
    job, arguments = _generate(workspace, path, output_dir, expected_version)
    return _confirmable(GatedTool.GENERATE, arguments, job.plan())


def generate(
    workspace: Workspace,
    confirm: Confirm,
    path: Project = WORKSPACE_ROOT,
    output_dir: OutputDir = None,
    expected_version: ExpectedVersion = "",
) -> GeneratePayload:
    """Regenerate the agent metadata, exactly as plan_generate described. Writes files.

    Needs the token plan_generate returned for the same arguments. A
    failed document is reported with GENERATION_FAILED, naming what was
    written and what failed.

    Args:
        workspace: The project the server serves.
        confirm: The token from plan_generate.
        path: The project folder.
        output_dir: Where the metadata lands.
        expected_version: The asserted metadata version.

    Returns:
        What `miri generate --json` prints.
    """
    job, arguments = _generate(workspace, path, output_dir, expected_version)
    _confirmed(confirm, GatedTool.GENERATE, arguments, job.plan())
    return job.run()


# --- build ---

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
) -> tuple[BuildJob, BuildArguments]:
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
        The job, and the arguments a token binds.
    """
    job = BuildJob.prepare(
        workspace.path(path, "path"),
        workspace.path(output_dir, "output_dir", must_exist=False)
        if output_dir
        else None,
        validate_first=validate_first,
        verify=verify,
        previous_releases=tuple(
            workspace.path(release, "previous_releases")
            for release in previous_releases or ()
        ),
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
    return job, arguments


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
    job, arguments = _build(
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
    return _confirmable(GatedTool.BUILD, arguments, job.plan())


def build(
    workspace: Workspace,
    confirm: Confirm,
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
) -> BuildPayload:
    """Build the wheel exactly as plan_build described. Runs project code; writes files.

    Needs the token plan_build returned for the same arguments. A failed
    verification keeps the wheel and reports VERIFICATION_FAILED with the
    MUST checks that failed.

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
        What `miri build --json` prints.

    Raises:
        ServiceError: The build's verdict, when it failed.
    """
    job, arguments = _build(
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
    _confirmed(confirm, GatedTool.BUILD, arguments, job.plan())
    run = job.run()
    for note in run.notes:
        log: Callable[[str], None] = (
            _LOG.warning if note.level is NoteLevel.WARNING else _LOG.info
        )
        log(note.text)
    failure = run.failure()
    if failure is not None:
        raise failure
    return run.payload()


# --- score --execute ---


def _score_execute(
    workspace: Workspace,
    wheel: str,
    profile: str,
    method: str,
    previous_releases: list[str] | None,
    compare_to: str | None,
    network: bool,
) -> tuple[Path, ScoreExecuteArguments]:
    """Resolve `score_execute`'s wheel and the arguments a token binds.

    Args:
        workspace: The project.
        wheel: The wheel, relative to it.
        profile: The Health profile.
        method: The Health method.
        previous_releases: Prior wheels.
        compare_to: An earlier report.
        network: Whether checks may reach endpoints.

    Returns:
        The wheel, and the arguments.
    """
    resolved = score_arguments(
        workspace, wheel, profile, method, previous_releases, compare_to, network
    )
    arguments = ScoreExecuteArguments(
        wheel=wheel,
        profile=profile,
        method=method,
        previous_releases=list(previous_releases or []),
        compare_to=compare_to,
        network=network,
    )
    return resolved["wheel_path"], arguments


def plan_score_execute(
    workspace: Workspace,
    wheel: Wheel,
    profile: Profile = DEFAULT_HEALTH_PROFILE,
    method: Method = HEALTH_METHOD_WEIGHTED_LINEAR,
    previous_releases: PreviousReleases = None,
    compare_to: CompareTo = None,
    network: Network = False,
) -> JsonObject:
    """Plan scoring with execution: the package it imports and the examples it runs.

    Returns what `miri score --execute --dry-run --json` prints and the
    `confirm` token `score_execute` needs. Running a wheel's code uses
    this machine's privileges; show the person the warning. Runs nothing.

    Args:
        workspace: The project the server serves.
        wheel: The wheel.
        profile: The Health profile.
        method: The Health method.
        previous_releases: Prior wheels.
        compare_to: An earlier report.
        network: Whether checks may reach endpoints.

    Returns:
        The plan and its token.
    """
    path, arguments = _score_execute(
        workspace, wheel, profile, method, previous_releases, compare_to, network
    )
    return _confirmable(GatedTool.SCORE_EXECUTE, arguments, plan_execution(path))


def score_execute(
    workspace: Workspace,
    confirm: Confirm,
    wheel: Wheel,
    profile: Profile = DEFAULT_HEALTH_PROFILE,
    method: Method = HEALTH_METHOD_WEIGHTED_LINEAR,
    previous_releases: PreviousReleases = None,
    compare_to: CompareTo = None,
    network: Network = False,
) -> JsonObject:
    """Score the wheel and run its code, as plan_score_execute described. Runs code.

    Needs the token plan_score_execute returned for the same arguments.
    Returns the lint-report-v1 document `miri score --execute --json`
    prints, with the execution checks assessed rather than skipped.

    Args:
        workspace: The project the server serves.
        confirm: The token from plan_score_execute.
        wheel: The wheel.
        profile: The Health profile.
        method: The Health method.
        previous_releases: Prior wheels.
        compare_to: An earlier report.
        network: Whether checks may reach endpoints.

    Returns:
        The lint-report-v1 document.
    """
    path, arguments = _score_execute(
        workspace, wheel, profile, method, previous_releases, compare_to, network
    )
    _confirmed(confirm, GatedTool.SCORE_EXECUTE, arguments, plan_execution(path))
    run = score_wheel(
        **score_arguments(
            workspace, wheel, profile, method, previous_releases, compare_to, network
        ),
        execute=True,
        consent=ExecutionConsent(granted=True, how=TOKEN_CONSENT),
    )
    return run.report.as_document()
