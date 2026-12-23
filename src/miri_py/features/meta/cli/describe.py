"""miri-py's `--describe` wiring — the DATA half (MIRI-CLI-015).

The document models and the click traversal live in
`miri_framework.cli.describe`; this module states OUR identity, OUR
annotations (what each command writes, runs, reaches and raises), and
keeps the historical dotted paths working.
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

from ....constants.cli import (
    PURL_TEMPLATE,
    SBOM_URL_TEMPLATE,
    SECURITY_POLICY_URL,
)
from ....constants.effects import (
    DESTRUCTIVE_COMMANDS,
    DESTRUCTIVE_FLAGS,
    MODEL_COMMANDS,
    MUTATING_COMMANDS,
    MUTATING_FLAGS,
    OPEN_WORLD_COMMANDS,
    OPEN_WORLD_FLAGS,
)
from ....constants.errors import COMMAND_ERROR_CODES, SHARED_ERROR_CODES
from ....core.deprecations import RECORD
from ....core.version_manager import VersionManager
from ..service.identity import ADVISORY_SOURCES, UPDATE_CHECK

# The annotations live in `constants.effects` and `constants.errors`,
# where the MCP server reads them too, so both fronts say the same thing.
CONFIG: Final[DescribeConfig] = DescribeConfig(
    purl_template=PURL_TEMPLATE,
    distribution=Distribution.PRIVATE,
    sbom_template=SBOM_URL_TEMPLATE,
    update_check=UPDATE_CHECK,
    advisory_sources=ADVISORY_SOURCES,
    security_policy=SECURITY_POLICY_URL,
    destructive_flags=DESTRUCTIVE_FLAGS,
    destructive_commands=DESTRUCTIVE_COMMANDS,
    mutating_flags=MUTATING_FLAGS,
    mutating_commands=MUTATING_COMMANDS,
    open_world_flags=OPEN_WORLD_FLAGS,
    open_world_commands=OPEN_WORLD_COMMANDS,
    model_commands=MODEL_COMMANDS,
    error_codes=COMMAND_ERROR_CODES,
    shared_error_codes=SHARED_ERROR_CODES,
    version_provider=VersionManager.get_version,
)


def build_describe_document(group: click.Group) -> dict:
    """Build the introspection document from the live command group.

    Args:
        group: The root click group (the same object that renders
            --help).

    Returns:
        The describe-v2 document as a JSON-ready dict.
    """
    return _build_describe_document(group, config=CONFIG, record=RECORD)
