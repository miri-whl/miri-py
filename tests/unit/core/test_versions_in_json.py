"""A version can sit under any of three keys, at any depth of a JSON file."""

from __future__ import annotations

from pathlib import Path

import pytest

from miri_py.core.version_manager import VersionManager, VersionSource

pytestmark = pytest.mark.unit


@pytest.mark.parametrize(
    ("text", "found"),
    [
        ('{"version": "1.0"}', [("version", "1.0")]),
        (
            '{"a": [{"miri_version": "2.0"}, 3, {"package_version": "4.0"}]}',
            [("a[0].miri_version", "2.0"), ("a[2].package_version", "4.0")],
        ),
        ('[[{"version": "1.0"}]]', [("[0][0].version", "1.0")]),
        ('{"version": {"version": "1.0"}}', [("version.version", "1.0")]),
        ('{"version": 1, "other": "1.0"}', []),
        ('"1.0"', []),
        ("{", []),
    ],
)
def test_each_version_is_reported_with_its_path(
    tmp_path: Path, text: str, found: list[tuple[str, str]]
) -> None:
    """The path names every key and index on the way down.

    Args:
        tmp_path: Where the file goes.
        text: The file's text.
        found: Each version's path and value.
    """
    path = tmp_path / "package.json"
    path.write_text(text)

    versions = VersionManager.extract_version_from_file(path)

    assert [(info.location, info.version) for info in versions] == found
    assert all(info.source_type is VersionSource.JSON for info in versions)
    assert all(info.file_path == path for info in versions)
