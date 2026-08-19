"""Unit tests for the PEP 702 deprecation scanner."""

from pathlib import Path

import pytest

from miri_py.parsers.deprecation_scanner import (
    DeprecationScanner,
    deprecations_for_migration_guide,
)

SOURCE = """
from typing_extensions import deprecated
import warnings


@deprecated("Use new_fetch instead; removed in 3.0")
def old_fetch():
    pass


@warnings.deprecated("No replacement planned")
def doomed():
    pass


class Client:
    @deprecated("Use Client.request instead; will be removed in v2.5")
    def call(self):
        pass


def healthy():
    pass
"""


def write_package(tmp_path: Path) -> Path:
    """Write a one-module fixture package."""
    package = tmp_path / "example_pkg"
    package.mkdir()
    (package / "api.py").write_text(SOURCE)
    return package


@pytest.mark.unit
class TestScanner:
    """Markers are found and parsed without importing the code."""

    def test_finds_all_marker_spellings(self, tmp_path: Path):
        """Bare, module-qualified, and method decorators are all detected."""
        markers = DeprecationScanner().scan_package(write_package(tmp_path))
        names = [marker.qualified_name for marker in markers]
        assert names == [
            "example_pkg.api.old_fetch",
            "example_pkg.api.doomed",
            "example_pkg.api.Client.call",
        ]

    def test_replacement_and_removal_parsed_from_message(self, tmp_path: Path):
        """The spec's SHOULD-shaped messages yield replacement and version."""
        markers = DeprecationScanner().scan_package(write_package(tmp_path))
        by_name = {marker.qualified_name: marker for marker in markers}
        old_fetch = by_name["example_pkg.api.old_fetch"]
        assert old_fetch.replacement == "new_fetch"
        assert old_fetch.removal_version == "3.0"
        method = by_name["example_pkg.api.Client.call"]
        assert method.replacement == "Client.request"
        assert method.removal_version == "2.5"

    def test_marker_without_replacement_keeps_gap_visible(self, tmp_path: Path):
        """A message naming no replacement produces None, not a guess."""
        markers = DeprecationScanner().scan_package(write_package(tmp_path))
        doomed = next(
            marker
            for marker in markers
            if marker.qualified_name == "example_pkg.api.doomed"
        )
        assert doomed.replacement is None
        assert doomed.removal_version is None

    def test_unparsable_file_is_skipped(self, tmp_path: Path):
        """Syntax errors never crash the scan."""
        package = write_package(tmp_path)
        (package / "broken.py").write_text("def broken(:\n")
        markers = DeprecationScanner().scan_package(package)
        assert len(markers) == 3


@pytest.mark.unit
class TestMigrationEntries:
    """Markers derive schema-shaped migration-guide entries (spec §6.2)."""

    def test_entries_match_schema_shape(self, tmp_path: Path):
        """Entries carry id/deprecated/replacement; empty replacement stays
        visible for check MIRI-PY-028 to flag."""
        entries = deprecations_for_migration_guide(write_package(tmp_path))
        assert len(entries) == 3
        for entry in entries:
            assert set(entry) >= {"id", "deprecated", "replacement", "migration"}
        doomed = next(e for e in entries if "doomed" in e["deprecated"])
        assert doomed["replacement"] == ""
        assert "removal_version" not in doomed
