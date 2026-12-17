"""The installed miri's version, as `miri version --json` reports it."""

from miri_framework.cli.distribution import VersionPayload

from ...._version import package_version


def version_info() -> VersionPayload:
    """The version of the miri that is running.

    The command wrapped this lookup in a bare `except` that reported
    "unknown"; the lookup cannot raise (it falls back to "0.0.0" when the
    package is neither installed nor beside its declaration), so that
    branch never ran.

    Returns:
        The payload `miri version --json` publishes.
    """
    return VersionPayload(version=package_version())
