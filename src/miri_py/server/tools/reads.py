"""The free tools: each a read command's work, answered as its `--json`.

None writes into the project or runs the project's code. Each calls the
same service function its command does and returns the record that
command prints, so a tool cannot know something its command does not
(phase 0.12.0, "One implementation"). Paths are read against the
workspace, and one that leaves it is refused.

Every body takes the workspace first, whether or not it reads a file: the
server binds it, and the agent sees only the arguments after it.
"""

from __future__ import annotations

import logging
from collections.abc import Collection
from pathlib import Path
from typing import Annotated, Final, TypedDict

from pydantic import Field

from miri_framework.cli.conformance import ConformanceReport
from miri_framework.cli.distribution import (
    ChangelogPayload,
    UpdatePayload,
    VersionPayload,
)
from miri_framework.cli.doctor import DoctorPayload
from miri_framework.cli.output import ErrorCode

from ...core.json_types import JsonObject
from ...features.doctor import diagnose
from ...linter.checks.constants import (
    DEFAULT_HEALTH_PROFILE,
    HEALTH_METHOD_WEIGHTED_LINEAR,
    HEALTH_METHODS,
    HEALTH_PROFILES,
)
from ...service.analysis import AnalyzePayload, QualityTool
from ...service.analysis import analyze_code as run_analysis
from ...service.analysis.code_quality import DEFAULT_TOOL_TIMEOUT_SECONDS
from ...service.changelog import changelog as release_changes
from ...service.check import CheckPayload, quick_check
from ...service.conformance import DrivableFamily, run_conformance
from ...service.core import ServiceError
from ...service.score import score_wheel
from ...service.update import check_update as compare_with_manifest
from ...service.validate import ValidationPayload, validate_project
from ...service.version import version_info
from ..workspace import WORKSPACE_ROOT, Workspace

_LOG = logging.getLogger(__name__)

ERROR_NOT_A_CHOICE: Final[str] = "{field} {value!r} is not one of: {choices}"

Project = Annotated[
    str,
    Field(
        description="The project folder, or a folder in it, relative to the "
        "project. The project itself when left out."
    ),
]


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
PreviousReleases = Annotated[
    list[str] | None,
    Field(
        description="Earlier release wheels of the same package, newest first, "
        "for the checks that compare releases."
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


def one_of(value: str, choices: Collection[str], field: str) -> str:
    """Refuse a value outside a closed set, as the command's choice does.

    Args:
        value: What the agent passed.
        choices: What the command accepts.
        field: The argument's name, for the refusal.

    Returns:
        The value.

    Raises:
        ServiceError: USAGE_ERROR naming the accepted values.
    """
    if value in choices:
        return value
    raise ServiceError(
        ErrorCode.USAGE_ERROR,
        ERROR_NOT_A_CHOICE.format(
            field=field, value=value, choices=", ".join(sorted(choices))
        ),
        details={"field": field},
    )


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
    Conformance and Health scores, every check's outcome, and the Substance
    section with its cheapest-first work order. Checks that need to run the
    wheel's examples are skipped and reported as unassessed, never passed.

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
    return run.report.as_document()


def check(workspace: Workspace, path: Project = WORKSPACE_ROOT) -> CheckPayload:
    """Check a project's structure and basic MIRI compliance, fast.

    Returns the record `miri check --json` prints. A non-compliant project
    is a result, not an error: is_compliant is false and errors says why.

    Args:
        workspace: The project the server serves.
        path: The project folder, relative to the project.

    Returns:
        The check payload.
    """
    return quick_check(workspace.path(path, "path"))


def validate(
    workspace: Workspace,
    path: Project = WORKSPACE_ROOT,
    strict: Annotated[
        bool, Field(description="Apply the strict validation rules.")
    ] = False,
) -> ValidationPayload:
    """Validate a project's layout and every agent-metadata document on disk.

    Returns the record `miri validate --json` prints. This checks that the
    metadata is well-formed; it does not assess checklist conformance,
    which needs a built wheel and the score tool. Nothing is fixed.

    Args:
        workspace: The project the server serves.
        path: The project folder, relative to the project.
        strict: Whether to apply the strict rules.

    Returns:
        The validation payload.
    """
    return validate_project(workspace.path(path, "path"), strict=strict)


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


def doctor(workspace: Workspace) -> DoctorPayload:
    """Diagnose the miri installation and the project folder it runs in.

    Returns the record `miri doctor --json` prints. Nothing is fixed.

    Args:
        workspace: The project the server serves.

    Returns:
        The diagnostics payload.
    """
    del workspace  # The probes read the process's folder: the workspace.
    return diagnose()


def conformance(
    workspace: Workspace,
    family: Annotated[
        DrivableFamily, Field(description="The behavioural check family to run.")
    ] = DrivableFamily.CLI,
) -> ConformanceReport:
    """Run one of the standard's behavioural check families against this miri.

    Returns the record `miri conformance --json` prints. A failed check is a
    result, not an error.

    Args:
        workspace: The project the server serves.
        family: Which family to run.

    Returns:
        The conformance report.
    """
    del workspace  # It checks miri itself, not the project.
    return run_conformance(family)


def version(workspace: Workspace) -> VersionPayload:
    """The version of the miri serving these tools.

    Returns the record `miri version --json` prints.

    Args:
        workspace: The project the server serves.

    Returns:
        The version payload.
    """
    del workspace  # It reports miri itself.
    return version_info()


def changelog(
    workspace: Workspace,
    since: Annotated[
        str | None,
        Field(description="Only releases after this version, such as 0.10.0."),
    ] = None,
) -> ChangelogPayload:
    """What each miri release added, changed, deprecated and removed.

    Returns the record `miri changelog --json` prints, including retired
    command-line surfaces, so a returning agent can catch up.

    Args:
        workspace: The project the server serves.
        since: Only releases after this version; all when None.

    Returns:
        The change feed.
    """
    del workspace  # It reports miri itself.
    return release_changes(since)


def check_update(workspace: Workspace) -> UpdatePayload:
    """Whether a newer miri release exists, and whether an advisory covers this one.

    Returns the record `miri check-update --json` prints. Asks the release
    manifest and the advisory sources over the network and installs
    nothing. When the manifest cannot be reached, update_available is null:
    not knowing is an answer, not an error.

    Args:
        workspace: The project the server serves.

    Returns:
        The update payload.
    """
    del workspace  # It reports miri itself.
    comparison = compare_with_manifest()
    # The command prints these on stderr.
    for warning in comparison.warnings:
        _LOG.warning(warning)
    return comparison.payload
