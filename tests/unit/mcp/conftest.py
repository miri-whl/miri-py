"""The driven-suite harness for Surface conformance.

Surface conformance is verified the way the standard specifies it: install
a fixture variant into the environment the surface serves, issue a
request, and assert on the returned envelope. The fixtures are the
standard's own (vendored by `scripts/sync_fixtures.py`), so our tests
exercise the same cases a future surface scorer would.
"""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

import pytest

from tests.support.consumption import (  # noqa: F401 — re-exported for tests
    FIXTURE_ROOT,
    GOLDENS_ROOT,
    METADATA_ROOT,
    TEMPLATE_DIR,
    VARIANT_PACKAGES,
    golden,
    make_installer,
)


@pytest.fixture()
def install_variant(tmp_path: Path, monkeypatch) -> Callable[[str], str]:
    """Install fixture variants into a throwaway environment.

    Args:
        tmp_path: pytest's per-test temporary directory.
        monkeypatch: pytest's patcher.

    Returns:
        A callable taking a variant name and returning its import name.
    """
    return make_installer(tmp_path, monkeypatch)
