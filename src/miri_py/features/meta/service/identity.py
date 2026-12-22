"""Where miri is distributed, as `--describe` declares it and `check-update` reads it (D6, D17).

The describe command builds its document from these, and the update
service reads the advisory sources from the same tuple. The service used
to build a default describe document to find them, which held the
framework's defaults rather than what miri declares.
"""

from __future__ import annotations

from typing import Final

from miri_framework.cli.describe import AdvisorySource, UpdateCheckPointer

from ....constants.cli import (
    ADVISORY_ARCHIVE_URL,
    LATEST_RELEASE_URL,
    UPDATE_CHECK_TYPE_GITHUB_RELEASES,
)
from ....core.lifecycle import AdvisorySourceKind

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
