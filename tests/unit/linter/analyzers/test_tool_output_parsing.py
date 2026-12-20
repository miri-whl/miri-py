"""Reading what the external analysis tools print.

Three functions with the same shape, each counting a closed set of
severities with an if/elif chain into separately-named counters:

* `_run_mypy_analysis` (92 lines, nesting depth 8) spelled the severity
  vocabulary **twice** — `severity == "error"` against the JSON output
  and `"error:" in line` against the text fallback — in two branches
  that must agree.
* `_run_bandit_analysis` (66 lines, depth 7) counted three severities
  into three named counters, which is one tally written three times.
* `_analyze_ast_docstrings` (37 lines, depth 7) opened, parsed, walked
  and classified in a single loop body.

The timeout (`120`) was written at five call sites across three
analyzers and the report cap (`[:20]`) at two, each with a comment
restating the number beside it.
"""

from __future__ import annotations

import ast
import json
import logging

import pytest

from miri_py.features.analyze.engine.bandit import BanditSeverity
from miri_py.linter.analyzers.base import MAX_REPORTED_ISSUES, TOOL_TIMEOUT_SECONDS
from miri_py.linter.analyzers.security_analyzer import (
    DOCUMENTED_CLASSES,
    DOCUMENTED_FUNCTIONS,
    TOTAL_CLASSES,
    TOTAL_FUNCTIONS,
    _bandit_findings,
    _docstring_counts,
)
from miri_py.linter.analyzers.type_analyzer import (
    PENALISED_SEVERITIES,
    MypySeverity,
    _mypy_score,
    _parse_mypy_output,
    _text_severity,
)


@pytest.fixture
def logger() -> logging.Logger:
    """A logger the parsers can report to.

    Returns:
        A throwaway logger.
    """
    return logging.getLogger("test.tool_output")


class TestMypySeverities:
    """One vocabulary for both output forms."""

    @pytest.mark.parametrize("severity", list(MypySeverity))
    def test_json_form(self, severity: MypySeverity) -> None:
        """Every severity is read out of the JSON output."""
        line = json.dumps({"severity": severity.value, "message": "m"})
        counts, records = _parse_mypy_output(line)

        assert counts[severity] == 1
        assert len(records) == 1

    @pytest.mark.parametrize("severity", list(MypySeverity))
    def test_text_form(self, severity: MypySeverity) -> None:
        """Every severity is read out of the text fallback too.

        This is the invariant the two hand-written lists could break: a
        severity known to one branch and not the other.
        """
        assert _text_severity(f"a.py:1: {severity.value}: something") is severity

    def test_the_two_forms_agree(self) -> None:
        """The same input in either form counts the same."""
        as_json = "\n".join(json.dumps({"severity": s.value}) for s in MypySeverity)
        as_text = "\n".join(f"a.py:1: {s.value}: m" for s in MypySeverity)

        assert _parse_mypy_output(as_json)[0] == _parse_mypy_output(as_text)[0]

    def test_unknown_json_severity_counts_as_an_error(self) -> None:
        """The chain defaulted to error; so does this."""
        counts, _ = _parse_mypy_output(json.dumps({"severity": "banana"}))

        assert counts[MypySeverity.ERROR] == 1

    def test_a_line_naming_nothing_counts_as_nothing(self) -> None:
        """Prose in the text output is not a finding."""
        assert _text_severity("Success: no issues found") is None

    def test_only_json_lines_become_records(self) -> None:
        """The text fallback counts but has nothing to record."""
        counts, records = _parse_mypy_output("a.py:1: error: bad")

        assert counts[MypySeverity.ERROR] == 1
        assert records == []

    def test_empty_output(self) -> None:
        """No output is no findings."""
        counts, records = _parse_mypy_output("")

        assert not counts
        assert records == []


class TestMypyScore:
    """What findings cost."""

    def test_clean_run(self) -> None:
        """No findings is a perfect score."""
        assert _mypy_score(0, 10) == 100.0

    def test_penalty_scales_with_files(self) -> None:
        """The penalty is per issue per file."""
        assert _mypy_score(5, 10) == 92.5

    def test_score_floors_at_zero(self) -> None:
        """A very bad run does not go negative."""
        assert _mypy_score(1000, 1) == 0.0

    def test_no_files_is_not_a_division(self) -> None:
        """Nothing checked scores perfectly rather than dividing."""
        assert _mypy_score(3, 0) == 100.0

    def test_notes_do_not_count_against_the_score(self) -> None:
        """Only errors and warnings are penalised."""
        assert MypySeverity.NOTE not in PENALISED_SEVERITIES
        assert (
            frozenset({MypySeverity.ERROR, MypySeverity.WARNING})
            == PENALISED_SEVERITIES
        )


class TestBandit:
    """Reading bandit's JSON report."""

    def _report(self, *severities: str) -> str:
        """A bandit report naming the given severities.

        Args:
            *severities: The severity of each finding, as written.

        Returns:
            The report as JSON.
        """
        return json.dumps(
            {
                "results": [
                    {
                        "filename": f"f{i}.py",
                        "line_number": i,
                        "test_name": f"B{i}",
                        "issue_severity": severity,
                        "issue_text": "t",
                    }
                    for i, severity in enumerate(severities)
                ]
            }
        )

    @pytest.mark.parametrize("severity", list(BanditSeverity))
    def test_each_severity_counts(
        self, severity: BanditSeverity, logger: logging.Logger
    ) -> None:
        """Every declared severity lands in its own tally."""
        counts, findings = _bandit_findings(self._report(severity.value), logger)

        assert counts[severity] == 1
        assert len(findings) == 1

    def test_severity_is_case_insensitive(self, logger: logging.Logger) -> None:
        """bandit writes HIGH; the chain lowercased before comparing."""
        counts, _ = _bandit_findings(self._report("HIGH", "Medium"), logger)

        assert counts[BanditSeverity.HIGH] == 1
        assert counts[BanditSeverity.MEDIUM] == 1

    def test_unknown_severity_lands_in_undefined(self, logger: logging.Logger) -> None:
        """It is reported, and counted as undefined rather than nowhere.

        This asserted `sum(counts.values()) == 0` — the finding appeared
        among the findings and in no bucket at all — because the
        analyzer had its own three-member `BanditSeverity` with no
        UNDEFINED. That enum was a duplicate of the one in
        `models/layers.py`, which has the fourth member for exactly this
        case, and merging them means an unrecognised severity is now
        counted where the vocabulary says it belongs.

        No published number moves: `BanditFindings` reads only the three
        real buckets, and they are still zero here.
        """
        counts, findings = _bandit_findings(self._report("unknown"), logger)

        assert len(findings) == 1
        assert findings[0].issue_severity is BanditSeverity.UNDEFINED
        assert counts[BanditSeverity.UNDEFINED] == 1
        for member in (
            BanditSeverity.HIGH,
            BanditSeverity.MEDIUM,
            BanditSeverity.LOW,
        ):
            assert counts[member] == 0, member

    def test_unparseable_output_is_reported(
        self, logger: logging.Logger, caplog: pytest.LogCaptureFixture
    ) -> None:
        """Bad JSON warns rather than raising."""
        with caplog.at_level(logging.WARNING):
            counts, findings = _bandit_findings("{not json", logger)

        assert not counts
        assert findings == []
        assert "bandit" in caplog.text.lower()

    def test_no_output(self, logger: logging.Logger) -> None:
        """Nothing on stdout is no findings."""
        assert _bandit_findings("", logger) == (
            _bandit_findings("", logger)[0].__class__(),
            [],
        )


class TestDocstringCounts:
    """Documented and total definitions in one module."""

    def test_counts(self) -> None:
        """Classes and public functions, documented or not."""
        counts = _docstring_counts(
            ast.parse(
                'class Documented:\n    """Has one."""\n'
                '    def public(self):\n        """Yes."""\n'
                '    def _private(self):\n        """Skipped."""\n'
                "class Bare:\n    pass\n"
                'def top():\n    """Doc."""\n'
                "async def agen():\n    pass\n"
            )
        )

        assert counts[TOTAL_CLASSES] == 2
        assert counts[DOCUMENTED_CLASSES] == 1
        assert counts[TOTAL_FUNCTIONS] == 3
        assert counts[DOCUMENTED_FUNCTIONS] == 2

    def test_private_functions_are_skipped(self) -> None:
        """A leading underscore excludes a function, as before."""
        counts = _docstring_counts(ast.parse("def _hidden():\n    pass\n"))

        assert counts[TOTAL_FUNCTIONS] == 0

    def test_async_functions_are_counted(self) -> None:
        """`AsyncFunctionDef` is a sibling of `FunctionDef`, not a subclass."""
        counts = _docstring_counts(ast.parse('async def f():\n    """Doc."""\n'))

        assert counts[TOTAL_FUNCTIONS] == 1
        assert counts[DOCUMENTED_FUNCTIONS] == 1

    def test_empty_module(self) -> None:
        """Nothing defined is nothing counted."""
        assert not _docstring_counts(ast.parse(""))


class TestSharedConstants:
    """The numbers that were repeated across analyzers."""

    def test_timeout_and_cap_are_named(self) -> None:
        """Five and two call sites respectively spelled these."""
        assert TOOL_TIMEOUT_SECONDS == 120
        assert MAX_REPORTED_ISSUES == 20
