"""The one pyproject.toml boundary."""

from pathlib import Path

import pytest

from miri_py.core.pyproject import PyprojectDocument

REQUIRED_MIRI_FIELDS = ("enabled", "version")


def write(tmp_path: Path, text: str) -> Path:
    """Write a pyproject into a project directory."""
    (tmp_path / "pyproject.toml").write_text(text)
    return tmp_path


@pytest.mark.unit
class TestReading:
    """What the document answers for a file that is not there."""

    def test_absent_file_is_none(self, tmp_path: Path):
        """A project without a pyproject is a valid input."""
        assert PyprojectDocument.read(tmp_path) is None

    def test_invalid_toml_is_none(self, tmp_path: Path):
        """Unparseable text is not a document."""
        assert PyprojectDocument.read(write(tmp_path, "[project\nname =")) is None

    def test_empty_file_declares_nothing(self, tmp_path: Path):
        """A valid but empty file is a document that declares nothing."""
        document = PyprojectDocument.read(write(tmp_path, ""))
        assert document is not None
        assert document.declared_name() == ""
        assert document.declared_versions() == ()
        assert not document.declares_miri()


@pytest.mark.unit
class TestIdentity:
    """Both identity tables, in precedence order."""

    def test_pep621_project_table(self, tmp_path: Path):
        """The [project] table names the package."""
        document = PyprojectDocument.read(
            write(tmp_path, '[project]\nname = "pkg"\nversion = "1.2.3"\n')
        )
        assert document is not None
        assert document.declared_name() == "pkg"
        assert [v.location for v in document.declared_versions()] == ["project.version"]

    def test_poetry_table_is_read_too(self, tmp_path: Path):
        """Reading only [project] left every Poetry project unnamed."""
        document = PyprojectDocument.read(
            write(tmp_path, '[tool.poetry]\nname = "pkg"\nversion = "1.2.3"\n')
        )
        assert document is not None
        assert document.declared_name() == "pkg"
        assert [v.version for v in document.declared_versions()] == ["1.2.3"]
        assert [v.location for v in document.declared_versions()] == [
            "tool.poetry.version"
        ]

    def test_project_wins_over_poetry(self, tmp_path: Path):
        """PEP 621 first, then Poetry."""
        document = PyprojectDocument.read(
            write(
                tmp_path,
                '[project]\nname = "modern"\nversion = "2.0"\n'
                '[tool.poetry]\nname = "legacy"\nversion = "1.0"\n',
            )
        )
        assert document is not None
        assert document.declared_name() == "modern"
        assert len(document.identity_tables()) == 2

    def test_one_malformed_table_does_not_cost_the_other(self, tmp_path: Path):
        """A non-string URL in one table must not unname the package."""
        document = PyprojectDocument.read(
            write(
                tmp_path,
                "[project]\nurls = { Home = 7 }\n"
                '[tool.poetry]\nname = "pkg"\nversion = "1.0"\n',
            )
        )
        assert document is not None
        assert document.project is None
        assert document.declared_name() == "pkg"
        assert len(document.malformed) == 1
        assert "project" in document.malformed[0]


@pytest.mark.unit
class TestToolTables:
    """The [tool.*] slices the codebase reads."""

    def test_miri_section_presence_is_separate_from_its_fields(self, tmp_path: Path):
        """An empty [tool.miri] is present and missing everything."""
        document = PyprojectDocument.read(write(tmp_path, "[tool.miri]\n"))
        assert document is not None
        assert document.declares_miri()
        assert document.missing_miri_fields(REQUIRED_MIRI_FIELDS) == [
            "enabled",
            "version",
        ]

    def test_declared_miri_fields_are_not_missing(self, tmp_path: Path):
        """A complete section is missing nothing."""
        document = PyprojectDocument.read(
            write(tmp_path, '[tool.miri]\nenabled = true\nversion = "1"\n')
        )
        assert document is not None
        assert document.missing_miri_fields(REQUIRED_MIRI_FIELDS) == []

    def test_console_scripts(self, tmp_path: Path):
        """[project.scripts] carries the entry points."""
        document = PyprojectDocument.read(
            write(tmp_path, '[project.scripts]\nmiri = "miri_py.cli.main:main"\n')
        )
        assert document is not None
        assert dict(document.console_scripts()) == {"miri": "miri_py.cli.main:main"}

    def test_package_data_drops_entries_that_are_not_pattern_lists(
        self, tmp_path: Path
    ):
        """A bad entry is dropped; the good ones survive."""
        document = PyprojectDocument.read(
            write(
                tmp_path,
                "[tool.setuptools.package-data]\n"
                'good = ["*.json"]\n'
                'bad = "not-a-list"\n',
            )
        )
        assert document is not None
        assert document.package_data == {"good": ("*.json",)}
