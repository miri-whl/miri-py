"""miri-py's `--describe` wiring — the DATA half (MIRI-CLI-015).

The document models and the click traversal live in
`miri_framework.cli.describe`, and OUR identity and annotations (what
each command writes, runs, reaches and raises) in
`service.identity.DESCRIBE_CONFIG`, which the MCP server reads too. This
module builds the document from the live click group and keeps the
historical dotted paths working.
"""

from __future__ import annotations

from typing import Final

import click

from miri_framework.cli.describe import (  # noqa: F401
    OSV_QUERY_URL,
    AdvisorySource,
    DescribeCommand,
    DescribeConfig,
    DescribeDocument,
    DescribeFlag,
    DescribeIdentity,
    Distribution,
    FlagLifecycle,
    UpdateCheckPointer,
)
from miri_framework.cli.describe import (
    build_describe_document as _build_describe_document,
)

from ....core.deprecations import RECORD
from ....core.json_types import JsonObject
from ..service.identity import DESCRIBE_CONFIG

# The wiring moved to the service layer, where the MCP server reads it;
# the old name stays for the dotted path.
CONFIG: Final[DescribeConfig] = DESCRIBE_CONFIG


def build_describe_document(group: click.Group) -> JsonObject:
    """Build the introspection document from the live command group.

    Args:
        group: The root click group (the same object that renders
            --help).

    Returns:
        The describe-v2 document as a JSON-ready dict.
    """
    return _build_describe_document(group, config=CONFIG, record=RECORD)
