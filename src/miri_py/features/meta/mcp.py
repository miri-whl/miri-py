"""miri's own commands as producer-server tools: conformance, version, changelog, check-update.

Each reports miri itself rather than the project, so each body sets the
workspace aside. What a command prints on stderr goes to the log.
"""

from __future__ import annotations

import logging
from typing import Annotated

from pydantic import Field

from miri_framework.cli.conformance import ConformanceReport
from miri_framework.cli.distribution import (
    ChangelogPayload,
    UpdatePayload,
    VersionPayload,
)

from ...core.mcp.workspace import Workspace
from . import (
    DrivableFamily,
    compare_with_manifest,
    release_changes,
    run_conformance,
    version_info,
)

_LOG = logging.getLogger(__name__)


def conformance(
    workspace: Workspace,
    family: Annotated[
        DrivableFamily, Field(description="The behavioural check family to run.")
    ] = DrivableFamily.CLI,
    previous: Annotated[
        str | None,
        Field(
            description="The previous release's --describe saved as JSON, a "
            "path in the project. The checks that compare releases are "
            "forfeited without it."
        ),
    ] = None,
    network: Annotated[
        bool,
        Field(
            description="Let the judge reach the network itself, to fetch "
            "the SBOM and query the advisory sources miri's --describe names."
        ),
    ] = False,
) -> ConformanceReport:
    """Run one of the standard's behavioural check families against this miri.

    Returns the record `miri conformance --json` prints. A failed check is a
    result, not an error.

    Args:
        workspace: The project the server serves, where `previous` is.
        family: Which family to run.
        previous: The previous release's saved --describe, or None.
        network: Whether the judge may reach the network.

    Returns:
        The conformance report.
    """
    # It checks miri itself, not the project; only the saved file is read
    # from the project.
    saved = None if previous is None else workspace.path(previous, "previous")
    return run_conformance(family, previous=saved, network=network)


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
