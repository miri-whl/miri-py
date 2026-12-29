"""A project's own changelog.json reaches its wheel, stamped by the build.

Two checks ask for a changelog in the wheel from the second release on, and
`generate` wrote none. A producer had to keep the file in the generated
folder, which most projects don't track, and edit its `generated_at` before
each build.
"""

from __future__ import annotations

import datetime as dt
import json
from pathlib import Path
from typing import Final

import pytest

from miri_framework.json_types import JsonObject
from miri_py.core.service import ServiceError
from miri_py.features.generate.engine.generator import (
    MetadataGenerator,
    PlannedAction,
    PlannedDocument,
)
from miri_py.features.generate.service import GenerateJob

pytestmark = pytest.mark.unit

CHANGELOG: Final[str] = "changelog.json"
SETTING: Final[str] = f'[tool.miri.changelog]\nsource = "{CHANGELOG}"\n'
OLD: Final[JsonObject] = {"version": "1.0.0", "added": [{"summary": "greet"}]}
CURRENT: Final[JsonObject] = {
    "version": "1.1.0",
    "changed": [{"summary": "greet takes a name", "symbols": ["greet"]}],
}
NEXT: Final[JsonObject] = {"version": "1.2.0", "fixed": [{"summary": "a typo"}]}


def _project(root: Path, *releases: JsonObject, setting: str = SETTING) -> Path:
    """A package at 1.1.0 with a changelog in its root.

    Args:
        root: Where to build it.
        releases: The changelog's releases, as written.
        setting: TOML appended to pyproject.toml.

    Returns:
        The project root.
    """
    package = root / "demo"
    package.mkdir()
    (package / "__init__.py").write_text('"""A package."""\n')
    (root / "pyproject.toml").write_text(
        f'[project]\nname = "demo"\nversion = "1.1.0"\n\n{setting}'
    )
    (root / CHANGELOG).write_text(
        json.dumps({"schema_version": "1", "releases": list(releases)})
    )
    return root


def _planned(project: Path) -> PlannedDocument | None:
    """What the plan says about changelog.json.

    Args:
        project: The project.

    Returns:
        Its entry, or None when the plan has none.
    """
    entries = {
        entry.name: entry for entry in MetadataGenerator(project).plan_metadata()
    }
    return entries.get(CHANGELOG)


def _refusal(project: Path) -> str:
    """The message a refused project gets.

    Args:
        project: The project.

    Returns:
        The error `generate` reports.
    """
    with pytest.raises(ServiceError) as raised:
        GenerateJob.prepare(project)
    assert not (project / "demo" / "agent-metadata").exists()
    return str(raised.value)


class TestTheSourceIsCopied:
    """What lands in the metadata folder."""

    def test_it_is_the_source_with_a_stamp(self, tmp_path: Path) -> None:
        """Every entry is kept as written, and only the stamp is new."""
        project = _project(tmp_path, CURRENT, OLD)
        results = MetadataGenerator(project).generate_all_metadata()

        written = json.loads(
            (project / "demo" / "agent-metadata" / CHANGELOG).read_text()
        )
        stamp = dt.datetime.fromisoformat(written.pop("generated_at"))
        assert results[CHANGELOG]
        assert written == json.loads((project / CHANGELOG).read_text())
        assert dt.datetime.now(dt.UTC) - stamp < dt.timedelta(minutes=1)

    def test_an_old_stamp_in_the_source_is_replaced(self, tmp_path: Path) -> None:
        """A producer who used to write the stamp by hand can leave it in."""
        project = _project(tmp_path, CURRENT)
        source = json.loads((project / CHANGELOG).read_text())
        source["generated_at"] = "2020-01-01T00:00:00+00:00"
        (project / CHANGELOG).write_text(json.dumps(source))
        MetadataGenerator(project).generate_all_metadata()

        written = (project / "demo" / "agent-metadata" / CHANGELOG).read_text()
        assert "2020-01-01" not in written

    def test_the_folder_readme_lists_it(self, tmp_path: Path) -> None:
        """The README beside it names every document there."""
        project = _project(tmp_path, CURRENT)
        MetadataGenerator(project).generate_all_metadata()

        readme = (project / "demo" / "agent-metadata" / "README.md").read_text()
        assert f"`{CHANGELOG}`" in readme

    def test_an_entry_for_the_next_release_is_left_out(self, tmp_path: Path) -> None:
        """The wheel's newest entry is the release it is, and the plan says so."""
        project = _project(tmp_path, NEXT, CURRENT, OLD)
        planned = _planned(project)
        MetadataGenerator(project).generate_all_metadata()

        written = json.loads(
            (project / "demo" / "agent-metadata" / CHANGELOG).read_text()
        )
        assert written["releases"] == [CURRENT, OLD]
        assert planned is not None
        assert planned.action is PlannedAction.WRITE
        assert "left out: 1.2.0" in planned.reason


class TestWithoutTheSetting:
    """A project that says nothing keeps what it had."""

    def test_nothing_is_planned(self, tmp_path: Path) -> None:
        """A changelog.json in the root isn't taken without the setting."""
        assert _planned(_project(tmp_path, CURRENT, setting="")) is None

    def test_a_file_in_the_metadata_folder_stays(self, tmp_path: Path) -> None:
        """A changelog kept in the metadata folder is still the producer's."""
        project = _project(tmp_path, CURRENT, setting="")
        kept = project / "demo" / "agent-metadata" / CHANGELOG
        kept.parent.mkdir()
        kept.write_text("mine")
        MetadataGenerator(project).generate_all_metadata()

        assert kept.read_text() == "mine"


class TestARefusedSource:
    """A changelog that can't ship stops the run before it writes anything."""

    @pytest.mark.parametrize(
        ("releases", "said"),
        [
            pytest.param([OLD], "no entry for 1.1.0", id="no-entry"),
            pytest.param([NEXT, OLD], "no entry for 1.1.0", id="only-others"),
            pytest.param([OLD, CURRENT], "newest first", id="order"),
            pytest.param([CURRENT, CURRENT], "each version once", id="twice"),
            pytest.param([], "$.releases", id="empty"),
            pytest.param([{"version": "soon"}], "'soon' is not PEP 440", id="version"),
            pytest.param(
                [{"version": "1.1.0", "added": ["greet"]}],
                "$.releases[0].added[0]",
                id="schema",
            ),
        ],
    )
    def test_the_message_says_what_is_wrong(
        self, tmp_path: Path, releases: list[JsonObject], said: str
    ) -> None:
        """Each refusal names the file and the fault.

        Args:
            tmp_path: Where the project is.
            releases: The changelog's releases.
            said: What the message must hold.
        """
        message = _refusal(_project(tmp_path, *releases))
        assert CHANGELOG in message
        assert said in message

    @pytest.mark.parametrize("text", ["[]", "{", ""])
    def test_a_file_that_is_no_object(self, tmp_path: Path, text: str) -> None:
        """Broken JSON is refused as text, never as a traceback.

        Args:
            tmp_path: Where the project is.
            text: The file's content.
        """
        project = _project(tmp_path, CURRENT)
        (project / CHANGELOG).write_text(text)
        assert "is not a JSON object" in _refusal(project)

    @pytest.mark.parametrize(
        ("source", "said"),
        [
            ("missing.json", "cannot be read"),
            ("../changelog.json", "is outside the project"),
            ("demo/agent-metadata/changelog.json", "is the file generation writes"),
        ],
    )
    def test_a_path_it_cannot_use(self, tmp_path: Path, source: str, said: str) -> None:
        """The setting is named when the path is the fault.

        Args:
            tmp_path: Where the project is.
            source: The declared path.
            said: What the message must hold.
        """
        setting = f'[tool.miri.changelog]\nsource = "{source}"\n'
        message = _refusal(_project(tmp_path, CURRENT, setting=setting))
        assert "[tool.miri.changelog] source" in message
        assert said in message

    @pytest.mark.parametrize("table", ["", 'sorce = "changelog.json"\n'])
    def test_a_table_without_a_source(self, tmp_path: Path, table: str) -> None:
        """An empty or misspelled table is refused, not ignored.

        Args:
            tmp_path: Where the project is.
            table: What the table holds.
        """
        setting = f"[tool.miri.changelog]\n{table}"
        message = _refusal(_project(tmp_path, CURRENT, setting=setting))
        assert "[tool.miri.changelog] source: Field required" in message
