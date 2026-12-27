"""Where miri is distributed, as `--describe` declares it and `check-update` reads it (D6, D17).

The describe command builds its document from these, and the update
service reads the advisory sources from the same tuple. The service used
to build a default describe document to find them, which held the
framework's defaults rather than what miri declares.

`DESCRIBE_CONFIG` is the whole describe wiring. It lives here, below both
front ends, so `--describe` and the MCP server's `miri_describe` tool
state one identity: the server may not import the CLI's module.
"""

from __future__ import annotations

from typing import Final

from miri_framework.cli.describe import (
    AdvisorySource,
    DescribeConfig,
    Distribution,
    UpdateCheckPointer,
)

from ....constants.cli import (
    ADVISORY_ARCHIVE_URL,
    LATEST_RELEASE_URL,
    PURL_TEMPLATE,
    SBOM_URL_TEMPLATE,
    SECURITY_POLICY_URL,
    UPDATE_CHECK_TYPE_GITHUB_RELEASES,
)
from ....constants.effects import (
    DESTRUCTIVE_COMMANDS,
    DESTRUCTIVE_FLAGS,
    MODEL_COMMANDS,
    MUTATING_COMMAND_FLAGS,
    MUTATING_COMMANDS,
    MUTATING_FLAGS,
    OPEN_WORLD_COMMANDS,
    OPEN_WORLD_FLAGS,
)
from ....constants.errors import COMMAND_ERROR_CODES, SHARED_ERROR_CODES
from ....core.lifecycle import AdvisorySourceKind
from ....core.version_manager import VersionManager

#: Where `check-update` reads the latest release.
UPDATE_CHECK: Final[UpdateCheckPointer] = UpdateCheckPointer(
    type=UPDATE_CHECK_TYPE_GITHUB_RELEASES, url=LATEST_RELEASE_URL
)

#: Two sources. miri's own OSV archive, attached to its releases, is
#: authoritative for miri. OSV's PyPI feed covers miri's dependencies,
#: which come from PyPI, and not miri itself, which is on no index (CLI
#: Spec §4.1), so nothing queries it for an advisory against miri.
ADVISORY_SOURCES: Final[tuple[AdvisorySource, ...]] = (
    AdvisorySource(
        type=AdvisorySourceKind.OSV_LOCAL, ecosystem=None, url=ADVISORY_ARCHIVE_URL
    ),
    AdvisorySource(authoritative=False),
)

# The annotations live in `constants.effects` and `constants.errors`,
# where the MCP server reads them too, so both fronts say the same thing.
DESCRIBE_CONFIG: Final[DescribeConfig] = DescribeConfig(
    purl_template=PURL_TEMPLATE,
    # Private by the standard's meaning, though the repository is public:
    # public OSV has no record of pkg:generic/miri-py, and the authority
    # is the osv-local archive each release attaches (CLI Lifecycle §8).
    # It becomes open-source once advisories reach a channel OSV indexes.
    distribution=Distribution.PRIVATE,
    sbom_template=SBOM_URL_TEMPLATE,
    update_check=UPDATE_CHECK,
    advisory_sources=ADVISORY_SOURCES,
    security_policy=SECURITY_POLICY_URL,
    destructive_flags=DESTRUCTIVE_FLAGS,
    destructive_commands=DESTRUCTIVE_COMMANDS,
    mutating_flags=MUTATING_FLAGS,
    command_mutating_flags=MUTATING_COMMAND_FLAGS,
    mutating_commands=MUTATING_COMMANDS,
    open_world_flags=OPEN_WORLD_FLAGS,
    open_world_commands=OPEN_WORLD_COMMANDS,
    model_commands=MODEL_COMMANDS,
    error_codes=COMMAND_ERROR_CODES,
    shared_error_codes=SHARED_ERROR_CODES,
    version_provider=VersionManager.get_version,
)
