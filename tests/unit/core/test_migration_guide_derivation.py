"""`generate` derives the migration guide's deprecations from the markers.

Lifecycle and Security Metadata §6 makes the PEP 702 markers the source
of truth for deprecation and the guide's `deprecations` a list derived
from them at build time. Nothing derived it: `generate` only re-stamped a
guide that already existed, and wrote none when there was none. So the
first `@deprecated` marker in a project failed MIRI-PY-029, a MUST, on a
clean build, which is what kept the marker off `MIRILinter` in 0.12.0.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Final

import jsonschema
import pytest
from pydantic import JsonValue

from miri_py.core.json_types import JsonObject
from miri_py.features.generate.engine.builders.migration_builder import (
    GuideOnDisk,
    previous_release_line,
)
from miri_py.features.generate.engine.generator import MetadataGenerator, PlannedAction

pytestmark = pytest.mark.unit

GUIDE: Final[str] = "migration-guide.json"
OLD_STAMP: Final[str] = "2020-01-01T00:00:00+00:00"
MARKED: Final[str] = '''"""API."""

import warnings


@warnings.deprecated(
    "old_greet is deprecated since 1.2.0 and will be removed in 2.0.0: "
    "use greet instead"
)
def old_greet(name: str) -> str:
    """Greet someone, the old way.

    Args:
        name: Who.

    Returns:
        A greeting.
    """
    return greet(name)


def greet(name: str) -> str:
    """Greet someone.

    Args:
        name: Who.

    Returns:
        A greeting.
    """
    return f"hi {name}"
'''
UNMARKED: Final[str] = MARKED.replace("@warnings.deprecated(", "@other(")


def _project(tmp_path: Path, source: str, version: str = "1.2.0") -> Path:
    """A generatable project whose one module is `source`.

    Args:
        tmp_path: Where to put it.
        source: The text of `demo_pkg/api.py`.
        version: The version pyproject declares.

    Returns:
        The project root.
    """
    root = tmp_path / "demo_proj"
    package = root / "demo_pkg"
    package.mkdir(parents=True)
    (package / "__init__.py").write_text('"""Demo."""\n')
    (package / "api.py").write_text(source)
    (root / "pyproject.toml").write_text(
        f'[project]\nname = "demo-pkg"\nversion = "{version}"\n'
    )
    return root


def _guide(generator: MetadataGenerator) -> JsonObject:
    """The guide the run wrote.

    Args:
        generator: The generator that ran.

    Returns:
        The parsed guide.
    """
    document: JsonObject = json.loads((generator.output_dir / GUIDE).read_text())
    return document


@pytest.fixture
def schema() -> JsonObject:
    """The vendored migration-guide schema.

    Returns:
        The parsed schema.
    """
    path = Path(__file__).parents[3] / "src/miri_py/schemas/migration-guide-v1.json"
    document: JsonObject = json.loads(path.read_text())
    return document


class TestWithoutAGuide:
    """A project with markers and no guide gets one."""

    def test_the_plan_writes_it_and_says_why(self, tmp_path: Path) -> None:
        """A dry run names the guide before the run writes it.

        Args:
            tmp_path: Where the project goes.
        """
        generator = MetadataGenerator(project_path=_project(tmp_path, MARKED))

        planned = {entry.name: entry for entry in generator.plan_metadata()}

        assert planned[GUIDE].action is PlannedAction.WRITE
        assert "(1)" in planned[GUIDE].reason

    def test_the_guide_lists_the_marker_and_validates(
        self, tmp_path: Path, schema: JsonObject
    ) -> None:
        """MIRI-PY-029 finds the marker; MIRI-PY-009 finds a valid guide.

        Args:
            tmp_path: Where the project goes.
            schema: The vendored migration-guide schema.
        """
        generator = MetadataGenerator(project_path=_project(tmp_path, MARKED))
        generator.generate_all_metadata()
        guide = _guide(generator)

        jsonschema.validate(guide, schema)
        assert guide["from_version"] == "1.1.x"
        assert guide["to_version"] == "1.2.0"
        assert guide["summary"] == {
            "breaking_changes": 0,
            "new_features": 0,
            "deprecations": 1,
        }
        [entry] = guide["deprecations"]
        assert entry["deprecated"] == "demo_pkg.api.old_greet"
        assert entry["replacement"] == "greet"
        assert entry["removal_version"] == "2.0.0"

    def test_no_markers_means_no_guide(self, tmp_path: Path) -> None:
        """A guide listing nothing is not started for nothing.

        Args:
            tmp_path: Where the project goes.
        """
        generator = MetadataGenerator(project_path=_project(tmp_path, UNMARKED))

        assert GUIDE not in {entry.name for entry in generator.plan_metadata()}
        generator.generate_all_metadata()
        assert not (generator.output_dir / GUIDE).exists()


class TestWithAGuide:
    """A shipped guide keeps the producer's content; its deprecations are derived."""

    def _ship(self, generator: MetadataGenerator, document: JsonObject) -> None:
        """Put a hand-written guide where the run will find it.

        Args:
            generator: The generator about to run.
            document: The guide.
        """
        generator.output_dir.mkdir(parents=True, exist_ok=True)
        (generator.output_dir / GUIDE).write_text(json.dumps(document))

    def test_the_list_and_its_count_are_replaced_and_the_rest_kept(
        self, tmp_path: Path
    ) -> None:
        """A hand-written entry with no marker goes; what the marker says comes.

        Args:
            tmp_path: Where the project goes.
        """
        generator = MetadataGenerator(project_path=_project(tmp_path, MARKED))
        self._ship(
            generator,
            {
                "from_version": "0.9.x",
                "to_version": "1.0.0",
                "generated_at": OLD_STAMP,
                "summary": {"breaking_changes": 2, "deprecations": 5},
                "deprecations": [{"id": "stale", "deprecated": "gone"}],
                "note": "keep me",
            },
        )

        planned = {entry.name: entry.action for entry in generator.plan_metadata()}
        generator.generate_all_metadata()
        guide = _guide(generator)

        assert planned[GUIDE] is PlannedAction.UPDATE
        assert list(guide) == [
            "from_version",
            "to_version",
            "generated_at",
            "summary",
            "deprecations",
            "note",
        ]
        assert guide["from_version"] == "0.9.x"
        assert guide["note"] == "keep me"
        assert guide["generated_at"] != OLD_STAMP
        assert guide["summary"] == {"breaking_changes": 2, "deprecations": 1}
        assert [entry["deprecated"] for entry in guide["deprecations"]] == [
            "demo_pkg.api.old_greet"
        ]

    def test_a_guide_without_a_list_and_nothing_to_list_gains_none(
        self, tmp_path: Path
    ) -> None:
        """Only the stamp moves when there is nothing to derive.

        Args:
            tmp_path: Where the project goes.
        """
        generator = MetadataGenerator(project_path=_project(tmp_path, UNMARKED))
        self._ship(generator, {"generated_at": OLD_STAMP, "note": "keep me"})

        generator.generate_all_metadata()
        guide = _guide(generator)

        assert set(guide) == {"generated_at", "note"}
        assert guide["generated_at"] != OLD_STAMP


class TestAGuideOfAnotherShape:
    """A hand-edited guide keeps whatever it says that isn't derived."""

    @pytest.mark.parametrize("summary", [None, 3, "two", []])
    def test_a_summary_that_is_not_an_object_is_left_alone(
        self, summary: JsonValue
    ) -> None:
        """There is no count in it to replace.

        Args:
            summary: What the guide has under `summary`.
        """
        shipped = GuideOnDisk.read({"summary": summary, "deprecations": 1})

        assert shipped is not None
        updated = shipped.with_deprecations([{"id": "a"}])
        assert updated["summary"] == summary
        assert updated["deprecations"] == [{"id": "a"}]

    @pytest.mark.parametrize("document", [None, 3, "guide", []])
    def test_a_guide_that_is_not_an_object_does_not_read(
        self, document: JsonValue
    ) -> None:
        """The generator refuses it instead of writing over it.

        Args:
            document: The whole document.
        """
        assert GuideOnDisk.read(document) is None


class TestPreviousReleaseLine:
    """Where a new guide migrates from."""

    @pytest.mark.parametrize(
        ("version", "line"),
        [
            ("0.11.2", "0.11.x"),
            ("0.12.0", "0.11.x"),
            ("2.3", "2.2.x"),
            ("1.0.0", "1.0.x"),
            ("1.4.0rc1", "1.3.x"),
        ],
    )
    def test_a_patch_stays_on_its_line_and_a_minor_steps_back(
        self, version: str, line: str
    ) -> None:
        """The first release of a major has no earlier line to name.

        Args:
            version: The release the guide migrates to.
            line: The line it migrates from.
        """
        assert previous_release_line(version) == line

    def test_a_version_pep_440_cannot_read_is_refused(self) -> None:
        """The guide's version pattern would reject what this made of it."""
        with pytest.raises(ValueError, match="PEP 440"):
            previous_release_line("latest")
