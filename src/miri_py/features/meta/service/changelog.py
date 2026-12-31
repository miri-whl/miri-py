"""The release history, as the machine-readable change feed (MIRI-CLI-029).

`RELEASES` in `releases` is the changelog's source of truth: typed entries a
returning agent can query with `since`, in the shape MIRI-CLI-029 settled
(releases as an array of objects; deprecations as structured surfaces with
removal targets and replacements). `miri changelog` and the MCP server
both read them through `changelog`.
"""

from __future__ import annotations

from typing import Final

from packaging.version import InvalidVersion, Version

from miri_framework.cli.distribution import ChangelogPayload
from miri_framework.cli.output import ErrorCode

from ....constants.errors import ExitCode
from ....core.service import ServiceError
from .releases import RELEASES as RELEASES

ERROR_SINCE_NOT_A_VERSION: Final[str] = (
    "--since {value!r} is not a version; give one such as 0.11.0"
)


def changelog(since_version: str | None = None) -> ChangelogPayload:
    """The releases a caller has not seen yet.

    Args:
        since_version: Only releases after this version; None for all.

    Returns:
        The change feed `miri changelog --json` publishes.

    Raises:
        ServiceError: VALIDATION when `since_version` is not a version. It
            used to be compared as text, which answered `ok: true` with a
            list a caller took for a delta; the standard's error envelope
            (§4) forbids accepting an invalid value and reporting success.
    """
    releases = list(RELEASES)
    if since_version is None:
        return ChangelogPayload(releases=releases)
    try:
        threshold = Version(since_version)
    except InvalidVersion as error:
        raise ServiceError(
            ErrorCode.VALIDATION,
            ERROR_SINCE_NOT_A_VERSION.format(value=since_version),
            exit_code=ExitCode.INVALID_USAGE,
        ) from error
    return ChangelogPayload(
        releases=[r for r in releases if Version(r.version) > threshold]
    )
