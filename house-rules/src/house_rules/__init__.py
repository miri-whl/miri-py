"""House rules: shared ast-grep rules, and a runner that holds each at a ceiling.

The `house-rules` command scans a repo with the shipped rules and the repo's
own, counts findings per rule, and fails when a count passes the ceiling the
repo's `house-rules.toml` records. See `docs/project/house-rules/plan.md` in
miri-py.
"""

from __future__ import annotations

from importlib.metadata import PackageNotFoundError, version

from house_rules.constants import DIST_NAME, UNKNOWN_VERSION


def package_version() -> str:
    """The installed version of house-rules.

    Returns:
        The version, or `unknown` when the package isn't installed.
    """
    try:
        return version(DIST_NAME)
    except PackageNotFoundError:
        return UNKNOWN_VERSION
