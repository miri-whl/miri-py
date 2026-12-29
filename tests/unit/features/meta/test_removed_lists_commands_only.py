"""A release's `removed` list holds commands and flags, each deprecated first.

0.14.0 also listed Python names there: the old linter package, the old
import paths and some constants. The standard's check on silent removals
reads that list as CLI surfaces, so each of the three failed it. Python
names a release drops go under `changed`.
"""

from __future__ import annotations

import pytest

from miri_framework.cli_checks.history import names
from miri_py.features.meta.service.changelog import RELEASES

pytestmark = pytest.mark.unit


def test_every_surface_the_newest_release_removes_was_deprecated_before() -> None:
    """An agent that read the earlier changelog was warned of each one."""
    *earlier, newest = RELEASES
    deprecated = [
        surface.surface.split()
        for release in earlier
        for surface in release.deprecations()
    ]

    unannounced = [
        entry
        for entry in newest.removed
        if not any(names(entry, surface) for surface in deprecated)
    ]

    assert unannounced == []
