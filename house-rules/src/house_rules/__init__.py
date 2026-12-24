"""House rules: shared ast-grep rules, and a runner that holds each at a ceiling.

The `house-rules` command scans a repo with the shipped rules and the repo's
own, counts findings per rule, and fails when a count passes the ceiling the
repo's `house-rules.toml` records. The user guide ships beside this module, in
`docs/` (`get_docs_dir()` returns the folder), and runnable examples in
`house_rules.examples`.
"""

from __future__ import annotations

from importlib.metadata import PackageNotFoundError, version

from house_rules.constants import DIST_NAME, UNKNOWN_VERSION

# MIRI discovery APIs (generated)
from ._miri import (
    get_agent_metadata as get_agent_metadata,
    get_docs_dir as get_docs_dir,
    get_examples_dir as get_examples_dir,
    get_templates_dir as get_templates_dir,
    get_usage_guide as get_usage_guide,
    list_examples as list_examples,
    show_quickstart as show_quickstart,
)


def package_version() -> str:
    """The installed version of house-rules.

    Returns:
        The version, or `unknown` when the package isn't installed.
    """
    try:
        return version(DIST_NAME)
    except PackageNotFoundError:
        return UNKNOWN_VERSION
