"""`score` as producer-server tools: the free read, and `--execute` behind its plan.

`score` reads the wheel without running it. `plan_score_execute` returns
what `miri score --execute --dry-run --json` prints with a confirm token,
and `score_execute` runs the wheel's code only with that token
(`core.mcp.confirm`), in the background (`core.mcp.background`). Both read their arguments through
`score_arguments`, so the two cannot read them differently.

Every body takes the workspace first: the server binds it, and the agent
sees only the arguments after it.
"""

from __future__ import annotations

import logging
from collections.abc import Mapping
from pathlib import Path, PurePosixPath
from typing import Annotated, Final, TypedDict

from pydantic import BaseModel, ConfigDict, Field, JsonValue

from ...core.json_types import JsonObject
from ...core.mcp import background
from ...core.mcp.arguments import Confirm, PreviousReleases, one_of
from ...core.mcp.background import LiveRun, RunStatus
from ...core.mcp.confirm import GatedTool, confirmable, confirmed
from ...core.mcp.origin import Author, Origin, Relayed, Relaying, relayed_pointer
from ...core.mcp.reports import LastReport
from ...core.mcp.workspace import Workspace
from . import (
    DEFAULT_HEALTH_PROFILE,
    HEALTH_METHOD_WEIGHTED_LINEAR,
    HEALTH_METHODS,
    HEALTH_PROFILES,
    ExecutionConsent,
    plan_execution,
    score_wheel,
)
from .service.execution import COMMAND_NAME

_LOG = logging.getLogger(__name__)


#: How the server's consent is given, named if the gate refuses anyway.
TOKEN_CONSENT: Final[str] = "a confirm token from plan_score_execute"
#: The `ScoreArguments` keys a token's inputs are read from.
KEY_WHEEL_PATH: Final = "wheel_path"
KEY_PREVIOUS_RELEASES: Final = "previous_releases"
KEY_COMPARE_TO: Final = "compare_to"
#: Where a lint report keeps what the wheel says about itself.
REPORT_ARTIFACT: Final[str] = "artifact"
#: The artifact's fields a wheel's author wrote as prose, copied from its
#: METADATA: the server relays them, it did not write them (§5.2). Names
#: and versions are identifiers the report is about, and stay the
#: server's.
RELAYED_ARTIFACT_FIELDS: Final[tuple[str, ...]] = (
    "summary",
    "author",
    "license",
    "homepage",
)


Wheel = Annotated[
    str,
    Field(
        description="The wheel to score, relative to the project folder, "
        "such as dist/pkg-1.0.0-py3-none-any.whl."
    ),
]


Profile = Annotated[
    str,
    Field(
        description="The versioned severity-weight profile for the Health score.",
        json_schema_extra={"enum": sorted(HEALTH_PROFILES)},
    ),
]


Method = Annotated[
    str,
    Field(
        description="The Health-score method.",
        json_schema_extra={"enum": list(HEALTH_METHODS)},
    ),
]


CompareTo = Annotated[
    str | None,
    Field(
        description="An earlier lint-report-v1 JSON for this package; the report "
        "then says what moved since it."
    ),
]


Network = Annotated[
    bool,
    Field(
        description="Let the checks reach live endpoints: attestations, VEX and "
        "security-policy URLs. Off unless asked for."
    ),
]


class ScoreArguments(TypedDict):
    """`score_wheel`'s arguments, resolved from a tool's.

    Attributes:
        wheel_path: The wheel, inside the project.
        profile: The Health profile, checked.
        method: The Health method, checked.
        previous_releases: Prior wheels, inside the project.
        compare_to: An earlier report, inside the project.
        network: Whether checks may reach endpoints.
    """

    wheel_path: Path
    profile: str
    method: str
    previous_releases: list[Path]
    compare_to: Path | None
    network: bool


def score_arguments(
    workspace: Workspace,
    wheel: str,
    profile: str,
    method: str,
    previous_releases: list[str] | None,
    compare_to: str | None,
    network: bool,
) -> ScoreArguments:
    """A score tool's arguments, checked and resolved inside the project.

    Shared by `score` and `score_execute`, so the two read their
    arguments one way.

    Args:
        workspace: The project.
        wheel: The wheel, relative to it.
        profile: The Health profile.
        method: The Health method.
        previous_releases: Prior wheels, relative to it.
        compare_to: An earlier report, relative to it.
        network: Whether checks may reach endpoints.

    Returns:
        The keyword arguments `score_wheel` takes.

    Raises:
        ServiceError: USAGE_ERROR for a path outside the project or a value
            outside a closed set; INVALID_PACKAGE_PATH for a missing wheel.
    """
    return ScoreArguments(
        wheel_path=workspace.path(wheel, "wheel"),
        profile=one_of(profile, HEALTH_PROFILES, "profile"),
        method=one_of(method, HEALTH_METHODS, "method"),
        previous_releases=[
            workspace.path(release, "previous_releases")
            for release in previous_releases or ()
        ],
        compare_to=(
            workspace.path(compare_to, "compare_to", must_exist=False)
            if compare_to
            else None
        ),
        network=network,
    )


class _RelayedArtifact(BaseModel):
    """The prose fields of a lint report's `artifact`, and the rest kept as it is.

    Attributes:
        summary: The wheel's METADATA summary.
        author: Its author.
        license: Its license.
        homepage: Its home page.
    """

    model_config = ConfigDict(frozen=True, extra="allow")

    summary: str | None = None
    author: str | None = None
    license: str | None = None
    homepage: str | None = None


class _ScoreReportSlice(BaseModel):
    """The one part of a lint report the relay reads.

    Attributes:
        artifact: What the wheel says about itself; None in a failure.
    """

    model_config = ConfigDict(frozen=True)

    artifact: _RelayedArtifact | None = None


class _ScoreCall(BaseModel):
    """The one argument of a score call the relay reads.

    Attributes:
        wheel: The wheel, relative to the project.
    """

    model_config = ConfigDict(frozen=True)

    wheel: str


def relayed_from_wheel(
    document: JsonObject, arguments: Mapping[str, JsonValue]
) -> Relaying | None:
    """The score report split by author: miri's rendering, and the wheel's own words.

    The report's `artifact` copies the wheel's METADATA summary, author,
    license and homepage. They are the project's words, so the server
    returns each in a content block of its own, marked with the wheel it
    came from, and leaves a pointer in their place (MCP Conformance §5.2).

    Args:
        document: The lint-report-v1 document the tool returns.
        arguments: The tool's arguments; `wheel` names the wheel.

    Returns:
        The split; None for a failure, which has no artifact, or an
        artifact whose prose fields are empty.
    """
    artifact = _ScoreReportSlice.model_validate(document).artifact
    if artifact is None:
        return None
    wheel = _ScoreCall.model_validate(dict(arguments)).wheel
    origin = Origin(author=Author.PROJECT, source=PurePosixPath(wheel).as_posix())
    relayed: list[Relayed] = []
    pointers: dict[str, str] = {}
    for field in RELAYED_ARTIFACT_FIELDS:
        text = getattr(artifact, field)
        if not text:
            continue
        relayed.append(Relayed(text=text, origin=origin))
        pointers[field] = relayed_pointer(len(relayed))
    if not relayed:
        return None
    rendered = {**artifact.model_dump(mode="json", exclude_unset=True), **pointers}
    return Relaying(
        rendered={**document, REPORT_ARTIFACT: rendered}, relayed=tuple(relayed)
    )


def score(
    workspace: Workspace,
    wheel: Wheel,
    profile: Profile = DEFAULT_HEALTH_PROFILE,
    method: Method = HEALTH_METHOD_WEIGHTED_LINEAR,
    previous_releases: PreviousReleases = None,
    compare_to: CompareTo = None,
    network: Network = False,
) -> JsonObject:
    """Score a wheel against the MIRI Standard checklist, without running its code.

    Returns the lint-report-v1 document `miri score --json` prints: the
    Conformance and Health scores, every check's outcome, `first_move` (the
    failing MUST checks by root cause, the root that clears the most others
    first), and the Substance section, whose rows each carry their fix's
    effort and whether it blocks the rest. Checks that need to run the
    wheel's examples are skipped and reported as unassessed, never passed.
    The server keeps the report, readable again at miri://project/score/last.

    Args:
        workspace: The project the server serves.
        wheel: The wheel, relative to the project.
        profile: The Health profile.
        method: The Health method.
        previous_releases: Earlier release wheels, newest first.
        compare_to: An earlier report to measure movement against.
        network: Whether checks may reach live endpoints.

    Returns:
        The lint-report-v1 document.

    Raises:
        ServiceError: USAGE_ERROR for a path outside the project or a value
            outside a closed set; INVALID_PACKAGE_PATH for a missing wheel.
    """
    run = score_wheel(
        **score_arguments(
            workspace, wheel, profile, method, previous_releases, compare_to, network
        )
    )
    # The command prints this one on stderr; the report carries the rest.
    if run.prior_report_warning:
        _LOG.warning(run.prior_report_warning)
    document = run.report.as_document()
    workspace.reports.keep(document)
    return document


class ScoreExecuteArguments(BaseModel):
    """What a plan_score_execute token binds.

    Attributes:
        wheel: The wheel.
        profile: The Health profile.
        method: The Health method.
        previous_releases: Prior wheels.
        compare_to: An earlier report.
        network: Whether checks may reach endpoints.
    """

    model_config = ConfigDict(frozen=True)

    wheel: str
    profile: str
    method: str
    previous_releases: list[str]
    compare_to: str | None
    network: bool


def _score_execute(
    workspace: Workspace,
    wheel: str,
    profile: str,
    method: str,
    previous_releases: list[str] | None,
    compare_to: str | None,
    network: bool,
) -> tuple[Path, ScoreExecuteArguments, tuple[Path, ...]]:
    """Resolve `score_execute`'s wheel, the arguments a token binds, and its inputs.

    Args:
        workspace: The project.
        wheel: The wheel, relative to it.
        profile: The Health profile.
        method: The Health method.
        previous_releases: Prior wheels.
        compare_to: An earlier report.
        network: Whether checks may reach endpoints.

    Returns:
        The wheel, the arguments, and every file the run reads: the wheel,
        the releases it is compared with, and the earlier report.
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
    wheel_path = resolved[KEY_WHEEL_PATH]
    compare = resolved[KEY_COMPARE_TO]
    inputs = (
        wheel_path,
        *resolved[KEY_PREVIOUS_RELEASES],
        *((compare,) if compare else ()),
    )
    return wheel_path, arguments, inputs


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
    path, arguments, inputs = _score_execute(
        workspace, wheel, profile, method, previous_releases, compare_to, network
    )
    return confirmable(
        GatedTool.SCORE_EXECUTE, arguments, plan_execution(path), inputs, workspace
    )


def score_execute(
    workspace: Workspace,
    wheel: Wheel,
    confirm: Confirm = "",
    profile: Profile = DEFAULT_HEALTH_PROFILE,
    method: Method = HEALTH_METHOD_WEIGHTED_LINEAR,
    previous_releases: PreviousReleases = None,
    compare_to: CompareTo = None,
    network: Network = False,
) -> RunStatus:
    """Start scoring the wheel and running its code, as plan_score_execute described.

    Needs the token plan_score_execute returned for the same arguments,
    and is refused when the wheel's bytes changed since the plan. Answers at once with the run's id: follow it with run_status, whose
    result, once the run has finished, is the lint-report-v1 document
    `miri score --execute --json` prints, with the execution checks
    assessed rather than skipped; the server keeps it as its last report.
    Refused with BUSY, the token unused, while another gated run is under
    way.

    Args:
        workspace: The project the server serves.
        wheel: The wheel.
        confirm: The token from plan_score_execute.
        profile: The Health profile.
        method: The Health method.
        previous_releases: Prior wheels.
        compare_to: An earlier report.
        network: Whether checks may reach endpoints.

    Returns:
        The run's status as it starts.
    """
    board = background.BOARD
    with board.claim():
        path, arguments, inputs = _score_execute(
            workspace, wheel, profile, method, previous_releases, compare_to, network
        )
        confirmed(
            confirm, GatedTool.SCORE_EXECUTE, arguments, plan_execution(path), inputs
        )
        resolved = score_arguments(
            workspace, wheel, profile, method, previous_releases, compare_to, network
        )
        return board.start(
            GatedTool.SCORE_EXECUTE,
            COMMAND_NAME,
            lambda live: _run_score_execute(resolved, live, workspace.reports),
        )


def _run_score_execute(
    arguments: ScoreArguments, live: LiveRun, reports: LastReport
) -> JsonObject:
    """Score a wheel and run its code, on its run's thread.

    Args:
        arguments: The resolved arguments `score_wheel` takes.
        live: The run, which takes its progress and its notes.
        reports: Where the server keeps its last report, once the run ends.

    Returns:
        The lint-report-v1 document.
    """
    run = score_wheel(
        **arguments,
        execute=True,
        consent=ExecutionConsent(granted=True, how=TOKEN_CONSENT),
        progress=live,
    )
    # The command prints this one on stderr; the report carries the rest.
    if run.prior_report_warning:
        _LOG.warning(run.prior_report_warning)
        live.note(run.prior_report_warning)
    document = run.report.as_document()
    reports.keep(document)
    return document
