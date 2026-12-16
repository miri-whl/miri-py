"""Reading an installed package's name and version.

`_extract_package_info` returned as soon as it saw a `Version:` line,
using whatever `name` held at that moment — so a METADATA file listing
`Version:` before `Name:` raised UnboundLocalError, which the
surrounding `except (OSError, UnicodeDecodeError)` did not catch. The
spec does not fix field order.

It also sliced the field names off with `line[5:]` and `line[8:]`, and
the `.dist-info` suffix with `[:-10]` — three lengths written as
numbers.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from miri_py.linter.distribution_identity import (
    DIST_INFO_SUFFIX,
    NAME_FIELD,
    VERSION_FIELD,
    DistributionIdentity,
    identity_from_directory_name,
    metadata_identity,
)
from miri_py.linter.wheel_discovery import WheelDiscoveryEngine


@pytest.fixture
def engine() -> WheelDiscoveryEngine:
    """A discovery engine.

    Returns:
        The engine under test.
    """
    return WheelDiscoveryEngine()


class TestMetadataFieldOrder:
    """Either order reads the same, and neither crashes."""

    @pytest.mark.parametrize(
        "body",
        [
            "Metadata-Version: 2.1\nName: demo\nVersion: 1.0\n",
            "Metadata-Version: 2.1\nVersion: 1.0\nName: demo\n",
        ],
        ids=["name-first", "version-first"],
    )
    def test_both_orders(self, tmp_path: Path, body: str) -> None:
        """Version-first used to raise UnboundLocalError."""
        metadata = tmp_path / "METADATA"
        metadata.write_text(body, encoding="utf-8")

        assert metadata_identity(metadata) == DistributionIdentity("demo", "1.0")

    def test_only_one_field_declares_nothing(self, tmp_path: Path) -> None:
        """Both are needed; one alone falls through to the directory."""
        metadata = tmp_path / "METADATA"
        metadata.write_text("Name: demo\n", encoding="utf-8")

        assert metadata_identity(metadata) is None

    def test_an_unreadable_file_declares_nothing(self, tmp_path: Path) -> None:
        """A missing file is reported, not raised."""
        assert metadata_identity(tmp_path / "absent") is None

    def test_field_names_are_not_sliced_by_length(self, tmp_path: Path) -> None:
        """Values are read by removing the prefix, not by index.

        `line[5:]` and `line[8:]` hardcoded the widths of `Name:` and
        `Version:`.
        """
        metadata = tmp_path / "METADATA"
        metadata.write_text(
            f"{NAME_FIELD}    spaced   \n{VERSION_FIELD} 2.0\n", encoding="utf-8"
        )

        assert metadata_identity(metadata) == DistributionIdentity("spaced", "2.0")


class TestDirectoryNameFallback:
    """When METADATA answers nothing."""

    def test_name_and_version(self, tmp_path: Path) -> None:
        """`<name>-<version>.dist-info`."""
        directory = tmp_path / f"demo-1.2.3{DIST_INFO_SUFFIX}"

        assert identity_from_directory_name(directory) == DistributionIdentity(
            "demo", "1.2.3"
        )

    def test_a_hyphenated_name(self, tmp_path: Path) -> None:
        """The split is at the last hyphen before a digit."""
        directory = tmp_path / f"my-demo-pkg-1.0{DIST_INFO_SUFFIX}"

        assert identity_from_directory_name(directory) == DistributionIdentity(
            "my-demo-pkg", "1.0"
        )

    def test_an_unparseable_name(self, tmp_path: Path) -> None:
        """A directory with no version yields nothing."""
        assert identity_from_directory_name(tmp_path / "nothing") is None


class TestEndToEnd:
    """The whole lookup."""

    def test_metadata_wins_over_the_directory_name(self, tmp_path: Path) -> None:
        """METADATA is the more reliable source, as before."""
        directory = tmp_path / f"wrong-9.9{DIST_INFO_SUFFIX}"
        directory.mkdir()
        (directory / "METADATA").write_text(
            "Name: right\nVersion: 1.0\n", encoding="utf-8"
        )

        assert WheelDiscoveryEngine()._extract_package_info(
            directory
        ) == DistributionIdentity("right", "1.0")

    def test_falls_back_to_the_directory(self, tmp_path: Path) -> None:
        """With no METADATA the directory name answers."""
        directory = tmp_path / f"demo-1.0{DIST_INFO_SUFFIX}"
        directory.mkdir()

        assert WheelDiscoveryEngine()._extract_package_info(
            directory
        ) == DistributionIdentity("demo", "1.0")

    def test_a_package_directory_finds_its_dist_info(
        self, tmp_path: Path, engine: WheelDiscoveryEngine
    ) -> None:
        """A package beside its dist-info resolves."""
        (tmp_path / "demo_pkg").mkdir()
        (tmp_path / f"demo_pkg-1.0{DIST_INFO_SUFFIX}").mkdir()

        assert engine._extract_package_info(
            tmp_path / "demo_pkg"
        ) == DistributionIdentity("demo_pkg", "1.0")
