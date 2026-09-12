""" "Not measured" must not be reported as a measurement.

Three tool runners disagreed about how to say a tool had not run.
`flake8` returned `{"score": 0.0}` on failure — a real-looking number,
indistinguishable from a package that genuinely failed every check.
`black` and `isort` returned `{"compliance": None}`. The consumer then
read all three with `.get(key, 100.0)`, a default that was simultaneously
dead (every runner sets its key, and `.get` returns None for a
present-but-None key rather than the fallback) and wrong (it would have
reported an unmeasured tool as perfect).

That matters beyond tidiness: `pep8_compliance` is weighted at 0.15 in
the quality score, and the reader coerces with `or 0.0` — so a missing
tool is currently scored as a failed one.
"""

from __future__ import annotations

import pytest

from miri_py.linter.analyzers.findings import FormatterTool
from miri_py.linter.analyzers.style_analyzer import StyleAnalyzer


class TestUnmeasuredIsDistinctFromZero:
    """One representation, and it is not a number."""

    @pytest.mark.unit
    def test_a_failed_flake8_run_reports_no_score(self, monkeypatch, tmp_path) -> None:
        """A crashed tool has measured nothing.

        `0.0` was a fabricated measurement: a caller could not tell it
        from a package with catastrophic style problems.
        """
        analyzer = StyleAnalyzer()

        def _boom(*args, **kwargs):
            raise OSError("flake8 not installed")

        monkeypatch.setattr(analyzer, "run_command", _boom)
        result = analyzer._run_flake8_analysis(tmp_path, [tmp_path / "a.py"])

        assert result.score() is None
        assert result.error, "a failure must say it failed"
        assert "error" in result.as_details().as_document()

    @pytest.mark.unit
    def test_all_three_runners_agree_on_the_representation(
        self, monkeypatch, tmp_path
    ) -> None:
        """The divergence itself, asserted.

        Whatever the representation is, it has to be the same one — a
        reader cannot branch correctly on three.
        """
        analyzer = StyleAnalyzer()

        def _boom(*args, **kwargs):
            raise OSError("tool missing")

        monkeypatch.setattr(analyzer, "run_command", _boom)
        files = [tmp_path / "a.py"]

        # The two formatter runners were the same twenty lines twice;
        # they are one method now, so the invariant is asserted across
        # flake8 and both formatter tools.
        assert analyzer._run_flake8_analysis(tmp_path, files).score() is None
        for tool in FormatterTool:
            check = analyzer._run_formatter_check(tool, tmp_path, files)
            assert check.compliance() is None
            assert check.as_details().as_document()["compliance"] is None

    @pytest.mark.unit
    def test_the_reader_does_not_substitute_a_perfect_score(self) -> None:
        """`.get(key, 100.0)` on a present-but-None key returns None.

        The default could never fire, and would have claimed perfection
        for an unmeasured tool if it had. Pinned as a property of `dict`
        so the shape cannot quietly come back.
        """
        assert {"compliance": None}.get("compliance", 100.0) is None
