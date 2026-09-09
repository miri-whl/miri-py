"""Running a package's tests under coverage.

`_run_coverage_analysis` was 115 lines at nesting depth 5. The pytest
and unittest attempts were the same block twice over — the same
`coverage run --data-file X --source Y -m <runner>` command, the same
run, the same appended output, the same `success = True`, the same
swallowing `except` — differing only in the module after `-m`, whether
the discovered test paths were appended, and the word in the log. Every
part of the invocation was a bare string, spelled three times across the
two attempts and the report.
"""

from __future__ import annotations

from dataclasses import FrozenInstanceError

import pytest

from miri_py.linter.analyzers.coverage_analyzer import (
    COVERAGE_COMMAND,
    COVERAGE_DATA_FILE,
    COVERAGE_JSON_FILE,
    COVERAGE_RUNNERS,
    CoverageRunner,
)


class CoverageRunnerVocabulary:
    """What distinguishes the two attempts."""

    def test_both_runners_are_declared(self) -> None:
        """pytest first, then unittest — the order the chain tried."""
        assert [runner.name for runner in COVERAGE_RUNNERS] == ["pytest", "unittest"]

    def test_pytest_is_given_the_discovered_paths(self) -> None:
        """It does not discover its own."""
        pytest_runner = COVERAGE_RUNNERS[0]

        assert pytest_runner.takes_paths is True
        assert pytest_runner.module_args == ("pytest",)

    def test_unittest_discovers_its_own(self) -> None:
        """`unittest discover` takes no paths."""
        unittest_runner = COVERAGE_RUNNERS[1]

        assert unittest_runner.takes_paths is False
        assert unittest_runner.module_args == ("unittest", "discover")

    def test_only_pytest_needs_a_probe(self) -> None:
        """unittest ships with Python, so it is never checked for.

        The chain guarded the pytest attempt with `_has_pytest()` and
        the unittest attempt with nothing; that difference is data now.
        """
        assert COVERAGE_RUNNERS[0].probe == "pytest"
        assert COVERAGE_RUNNERS[1].probe == ""

    @pytest.mark.parametrize("runner", list(COVERAGE_RUNNERS))
    def test_every_runner_names_itself(self, runner: CoverageRunner) -> None:
        """The log line is derived from the runner, not written twice."""
        assert runner.name

    def test_runner_records_are_frozen(self) -> None:
        """The table is configuration, not state."""
        with pytest.raises(FrozenInstanceError):
            COVERAGE_RUNNERS[0].name = "other"  # type: ignore[misc]


class TestCommandVocabulary:
    """The coverage.py invocation, named once."""

    def test_command_parts_are_named(self) -> None:
        """Each was a bare string in three separate command lists."""
        assert COVERAGE_COMMAND == "coverage"
        assert COVERAGE_DATA_FILE == ".coverage"
        assert COVERAGE_JSON_FILE == "coverage.json"
