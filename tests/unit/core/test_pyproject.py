"""The one pyproject.toml boundary."""

from pathlib import Path
from typing import Final

import pytest
from click.testing import CliRunner

from miri_py.app.cli import miri
from miri_py.core.package_layout import has_miri_config
from miri_py.core.pyproject import MiriTableError, PyprojectDocument
from miri_py.features.init.service import without_miri_sections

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

    def test_an_absent_miri_table_answers_as_an_empty_one(self, tmp_path: Path) -> None:
        """A reader asks its question without checking for the table first.

        Args:
            tmp_path: The project directory.
        """
        document = PyprojectDocument.read(write(tmp_path, ""))

        assert document is not None
        settings = document.miri_settings()
        assert settings.exclude == ()
        assert settings.misspellings() == ()
        assert settings.changelog_source() is None
        assert not settings.lifecycle_settings().is_private()


@pytest.mark.unit
class TestWhatTheMiriTableSays:
    """The questions the table answers for its readers."""

    def test_misspellings_covers_both_tables(self, tmp_path: Path) -> None:
        """A misspelled key is named, whichever of the two tables holds it.

        Args:
            tmp_path: The project directory.
        """
        text = '[tool.miri]\nexclud = []\n[tool.miri.lifecycle]\nPurl = "x"\n'
        document = PyprojectDocument.read(write(tmp_path, text))

        assert document is not None
        first, second = document.miri_settings().misspellings()
        assert "[tool.miri] exclud" in first
        assert "[tool.miri.lifecycle] Purl" in second

    def test_changelog_source(self, tmp_path: Path) -> None:
        """The path is the one the file wrote.

        Args:
            tmp_path: The project directory.
        """
        text = '[tool.miri.changelog]\nsource = "docs/changelog.json"\n'
        document = PyprojectDocument.read(write(tmp_path, text))

        assert document is not None
        assert document.miri_settings().changelog_source() == "docs/changelog.json"

    @pytest.mark.parametrize(
        ("text", "forbidden"),
        [
            ("", False),
            ('[tool.miri.lifecycle]\ndistribution = "private"\n', True),
            ('[tool.miri.lifecycle]\ndistribution = "open-source"\n', False),
            ('[project]\nclassifiers = ["Private :: Do Not Upload"]\n', True),
            ('[tool.poetry]\nclassifiers = ["Private :: Do Not Upload"]\n', True),
        ],
    )
    def test_forbids_upload(self, tmp_path: Path, text: str, forbidden: bool) -> None:
        """Either statement keeps the project off a public index.

        Args:
            tmp_path: The project directory.
            text: The file.
            forbidden: Whether it says the distribution is private.
        """
        document = PyprojectDocument.read(write(tmp_path, text))

        assert document is not None
        assert document.forbids_upload() is forbidden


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
        assert document.project_version() == "1.2.3"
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
            write(tmp_path, '[project.scripts]\nmiri = "miri_py.app.cli:main"\n')
        )
        assert document is not None
        assert dict(document.console_scripts()) == {"miri": "miri_py.app.cli:main"}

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


@pytest.mark.unit
class TestAWrongTypeInTheMiriTable:
    """A `[tool.miri]` value of the wrong type is refused in plain words."""

    @pytest.mark.parametrize(
        ("text", "message"),
        [
            (
                "[tool.miri.lifecycle]\nartifact_kind = 3\n",
                "[tool.miri.lifecycle] artifact_kind must be text, not 3",
            ),
            (
                '[tool.miri]\nlifecycle = "x"\n',
                "[tool.miri] lifecycle must be a table, not 'x'",
            ),
            (
                "[tool.miri]\nversion = 0.14\n",
                "[tool.miri] version must be text, not 0.14",
            ),
            (
                "[tool.miri]\nenabled = 7\n",
                "[tool.miri] enabled must be true or false, not 7",
            ),
            (
                '[tool.miri]\nexclude = "gen/*"\n',
                "[tool.miri] exclude must be a list, not 'gen/*'",
            ),
            (
                '[tool.miri]\nexclude = ["gen/*", 4]\n',
                "[tool.miri] exclude.1 must be text, not 4",
            ),
            (
                '[tool.miri.lifecycle]\nadvisory_sources = ["osv"]\n',
                "[tool.miri.lifecycle] advisory_sources.0 must be a table, not 'osv'",
            ),
        ],
    )
    def test_the_message_names_the_key_and_the_type(
        self, tmp_path: Path, text: str, message: str
    ) -> None:
        """It was pydantic's own report, with a link to its error pages.

        Args:
            tmp_path: The project directory.
            text: The file.
            message: What the refusal says.
        """
        with pytest.raises(MiriTableError) as raised:
            PyprojectDocument.read(write(tmp_path, text))

        assert str(raised.value) == f"pyproject.toml: {message}"

    def test_every_wrong_value_is_named(self, tmp_path: Path) -> None:
        """Two mistakes take one run to find, not two.

        Args:
            tmp_path: The project directory.
        """
        text = "[tool.miri]\nversion = 1\n[tool.miri.lifecycle]\npurl = 2\n"

        with pytest.raises(MiriTableError) as raised:
            PyprojectDocument.read(write(tmp_path, text))

        assert "[tool.miri] version must be text, not 1" in str(raised.value)
        assert "[tool.miri.lifecycle] purl must be text, not 2" in str(raised.value)

    @pytest.mark.parametrize("command", ["init", "generate", "validate"])
    def test_each_command_prints_the_whole_message(
        self, tmp_path: Path, command: str
    ) -> None:
        """`init` ended in a traceback, and `validate` lost the table's name.

        Args:
            tmp_path: The project directory.
            command: The command to run.
        """
        (tmp_path / "pkg").mkdir()
        (tmp_path / "pkg" / "__init__.py").write_text("")
        write(tmp_path, '[project]\nname = "pkg"\n[tool.miri]\nversion = 1\n')

        result = CliRunner().invoke(miri, [command, str(tmp_path)])

        printed = " ".join(result.output.split())
        assert result.exit_code == 1
        assert isinstance(result.exception, SystemExit)
        assert "[tool.miri] version must be text, not 1" in printed

    def test_a_missing_field_names_its_table(self, tmp_path: Path) -> None:
        """The terminal read `[tool.miri]` as a style and printed nothing.

        Args:
            tmp_path: The project directory.
        """
        (tmp_path / "pkg").mkdir()
        (tmp_path / "pkg" / "__init__.py").write_text("")
        write(tmp_path, '[project]\nname = "pkg"\n[tool.miri]\nenabled = true\n')

        result = CliRunner().invoke(miri, ["validate", str(tmp_path)])

        printed = " ".join(result.output.split())
        assert "Missing required field in [tool.miri]: version" in printed


LIFECYCLE_ONLY: Final[str] = (
    '[project]\nname = "pkg"\n\n[tool.miri.lifecycle]\ndistribution = "private"\n'
)


@pytest.mark.unit
class TestAProjectWithOnlyAMiriSubtable:
    """`[tool.miri.lifecycle]` alone is MIRI configuration."""

    @staticmethod
    def project(tmp_path: Path, text: str) -> Path:
        """A project with one package and this pyproject.

        Args:
            tmp_path: The project directory.
            text: The file.

        Returns:
            The project directory.
        """
        (tmp_path / "pkg").mkdir()
        (tmp_path / "pkg" / "__init__.py").write_text("")
        return write(tmp_path, text)

    def test_validate_names_the_missing_fields(self, tmp_path: Path) -> None:
        """It said the project had no MIRI configuration.

        Args:
            tmp_path: The project directory.
        """
        project = self.project(tmp_path, LIFECYCLE_ONLY)

        result = CliRunner().invoke(miri, ["validate", str(project)])

        printed = " ".join(result.output.split())
        assert "No MIRI configuration" not in printed
        assert "Missing required field in [tool.miri]: enabled" in printed

    def test_init_refuses_rather_than_dropping_it(self, tmp_path: Path) -> None:
        """Without --force, `init` deleted the table and reported success.

        Args:
            tmp_path: The project directory.
        """
        project = self.project(tmp_path, LIFECYCLE_ONLY)

        result = CliRunner().invoke(miri, ["init", str(project)])

        assert (project / "pyproject.toml").read_text() == LIFECYCLE_ONLY
        assert result.exit_code == 1
        assert "--force" in result.output

    @pytest.mark.parametrize(
        ("text", "declared"),
        [
            ("[tool.miri]\n", True),
            ("  [ tool.miri ]  # ours\n", True),
            ("[tool.miri.lifecycle]\n", True),
            ("[[tool.miri.lifecycle.advisory_sources]]\n", True),
            ("# [tool.miri]\n", False),
            ("[tool.miriam]\n", False),
            ("[tool.other]\n", False),
        ],
    )
    def test_what_counts_as_configuration(
        self, tmp_path: Path, text: str, declared: bool
    ) -> None:
        """A table header under `tool.miri`, and nothing that resembles one.

        Args:
            tmp_path: The project directory.
            text: The file.
            declared: Whether it declares MIRI configuration.
        """
        assert has_miri_config(write(tmp_path, text)) is declared

    def test_force_replaces_miri_tables_and_only_those(self) -> None:
        """An array of tables was left behind, and `[tool.miriam]` was dropped."""
        kept = '[tool.miriam]\nname = "hers"\n'
        text = (
            "[tool.miri]\nenabled = true\n"
            '[[tool.miri.lifecycle.advisory_sources]]\ntype = "osv"\n' + kept
        )

        assert without_miri_sections(text).strip() == kept.strip()
