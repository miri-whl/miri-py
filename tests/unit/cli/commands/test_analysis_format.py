"""Each `--format` of `analyze-code` knows whether and where it writes."""

from pathlib import Path

import pytest
from click.testing import CliRunner

from miri_py.cli.commands.analyze_cmd import FILE_WRITERS, AnalysisFormat
from miri_py.cli.main import miri

USAGE_EXIT = 2

NAMED = Path("results.out")


@pytest.mark.unit
class TestDestination:
    """A file format writes where it was told, or to its default."""

    @pytest.mark.parametrize("format", [AnalysisFormat.JSON, AnalysisFormat.CSV])
    def test_a_file_format_defaults_to_its_own_path(
        self, format: AnalysisFormat
    ) -> None:
        """With no `--output`, the format's default path is used."""
        assert format.default_path is not None
        assert format.destination(None) == format.default_path

    @pytest.mark.parametrize("format", [AnalysisFormat.JSON, AnalysisFormat.CSV])
    def test_output_overrides_the_default(self, format: AnalysisFormat) -> None:
        """A named path wins."""
        assert format.destination(NAMED) == NAMED

    @pytest.mark.parametrize("format", [AnalysisFormat.RICH, AnalysisFormat.TABLE])
    def test_a_terminal_format_writes_nothing(self, format: AnalysisFormat) -> None:
        """`--output` is ignored by a terminal format, as it always was."""
        assert format.destination(NAMED) is None
        assert format.destination(None) is None

    def test_every_file_format_has_a_writer(self) -> None:
        """A format that has a destination must have a writer to reach it."""
        writing = {member for member in AnalysisFormat if member.writes_file()}
        assert writing == set(FILE_WRITERS)

    def test_a_format_is_found_by_its_name(self) -> None:
        """The click choice's string becomes the member."""
        assert AnalysisFormat("csv") is AnalysisFormat.CSV


@pytest.mark.unit
@pytest.mark.cli
class TestOutputWithATerminalFormat:
    """`-o` with `rich` or `table` is refused, not silently ignored."""

    @pytest.mark.parametrize("format", [AnalysisFormat.RICH, AnalysisFormat.TABLE])
    def test_it_is_a_usage_error(self, tmp_path: Path, format: AnalysisFormat) -> None:
        """Nothing runs and nothing is written; the message names the fix."""
        target = tmp_path / NAMED
        result = CliRunner().invoke(
            miri,
            ["analyze-code", str(tmp_path), "--format", format, "-o", str(target)],
        )
        assert result.exit_code == USAGE_EXIT
        assert "--format json or --format csv" in result.output
        assert not target.exists()

    def test_the_default_format_is_refused_too(self, tmp_path: Path) -> None:
        """`rich` is the default, so a bare `-o` was the common silent case."""
        result = CliRunner().invoke(
            miri, ["analyze-code", str(tmp_path), "-o", str(tmp_path / NAMED)]
        )
        assert result.exit_code == USAGE_EXIT
