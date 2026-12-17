"""`analyze-code --include-miri` is deprecated in 0.12.0 and goes in 0.14.0.

The flag, on by default, adds a row scored by `MIRILinter`, the layered
linter from before the standard numbered its checks. The help offered
`--no-include-miri`, which did not exist, so the row could not be left
out at all. The class carries a PEP 702 marker with the same dates, which
is what puts it in the migration guide `generate` writes.
"""

from __future__ import annotations

from pathlib import Path
from typing import Final
from unittest.mock import patch

import pytest
from click.testing import CliRunner, Result

from miri_framework.cli.output import ErrorCode
from miri_py.cli.main import miri
from miri_py.core.deprecation_scanner import DeprecationScanner
from miri_py.core.deprecations import deprecation_for, deprecation_warning
from miri_py.linter import main as linter_main
from miri_py.service.core import ServiceError

SERVICE: Final[str] = "miri_py.cli.commands.analyze_cmd.run_analysis"
SURFACE: Final[str] = "analyze-code --include-miri"
REMOVED_IN: Final[str] = "0.14.0"
LINTER_NAME: Final[str] = "miri_py.linter.main.MIRILinter"
CLASS_REPLACEMENT: Final[str] = "score_wheel"
USAGE_EXIT: Final[int] = 2


class _Service:
    """Stands in for the analysis service: records the flag, runs nothing.

    Attributes:
        include_miri: What the command passed, or None before a call.
    """

    def __init__(self) -> None:
        """Start with no call recorded."""
        self.include_miri: bool | None = None

    def __call__(self, *args: object, include_miri: bool, **kwargs: object) -> None:
        """Record the flag and fail as the service would.

        Args:
            *args: The command's positional arguments, unused.
            include_miri: Whether the command asked for the miri row.
            **kwargs: The command's other keyword arguments, unused.

        Raises:
            ServiceError: Always, so the command stops before rendering.
        """
        self.include_miri = include_miri
        raise ServiceError(ErrorCode.ANALYSIS_FAILED, "stubbed")


def _run(tmp_path: Path, *flags: str) -> tuple[Result, _Service]:
    """Run `analyze-code` on an empty folder with the service stubbed.

    Args:
        tmp_path: The folder to analyse.
        *flags: Extra command-line arguments.

    Returns:
        The CLI result, with stderr kept apart, and the stub it called.
    """
    service = _Service()
    with patch(SERVICE, service):
        result = CliRunner(mix_stderr=False).invoke(
            miri, ["analyze-code", str(tmp_path), *flags]
        )
    return result, service


@pytest.mark.unit
@pytest.mark.cli
class TestTheFlag:
    """The row still runs by default, and says it is going."""

    def test_the_row_runs_by_default_with_the_records_warning(
        self, tmp_path: Path
    ) -> None:
        """The warning comes from the record: one date, one replacement.

        Args:
            tmp_path: The folder to analyse.
        """
        result, service = _run(tmp_path)

        assert service.include_miri is True
        assert deprecation_warning(SURFACE) in result.stderr
        assert "--no-include-miri" in result.stderr

    def test_no_include_miri_leaves_the_row_out_without_a_warning(
        self, tmp_path: Path
    ) -> None:
        """The switch the help offered exists, and asks for no row.

        Args:
            tmp_path: The folder to analyse.
        """
        result, service = _run(tmp_path, "--no-include-miri")

        assert result.exit_code != USAGE_EXIT
        assert service.include_miri is False
        assert "deprecated" not in result.stderr

    def test_the_warning_stays_off_stdout_under_json(self, tmp_path: Path) -> None:
        """Stdout carries the envelope and nothing else (MIRI-CLI-011).

        Args:
            tmp_path: The folder to analyse.
        """
        result, _ = _run(tmp_path, "--json")

        assert "deprecated" not in result.stdout
        assert deprecation_warning(SURFACE) in result.stderr

    def test_the_record_names_the_release_and_the_replacement(self) -> None:
        """`changelog` and `--describe` read the same record."""
        record = deprecation_for(SURFACE)

        assert record is not None
        assert record.removed_in == REMOVED_IN
        assert record.replacement == "score"


@pytest.mark.unit
class TestTheClass:
    """`MIRILinter` itself carries the deprecation, with the flag's dates."""

    def test_constructing_it_warns(self) -> None:
        """PEP 702: the marker warns at the call, naming the way out."""
        with pytest.warns(DeprecationWarning, match=REMOVED_IN) as caught:
            linter_main.MIRILinter()

        assert CLASS_REPLACEMENT in str(caught[0].message)

    def test_the_scanner_reads_the_replacement_and_the_release(self) -> None:
        """What `generate` derives the guide's entry from.

        MIRI-PY-028 needs both read off the message, and MIRI-PY-031
        needs the replacement in api_index, which `score_wheel` is.
        """
        source = Path(linter_main.__file__).read_text(encoding="utf-8")
        markers = DeprecationScanner().scan_source(
            source, "miri_py.linter.main", "main.py"
        )

        assert [marker.qualified_name for marker in markers] == [LINTER_NAME]
        assert markers[0].replacement == CLASS_REPLACEMENT
        assert markers[0].removal_version == REMOVED_IN
