"""An external tool that did not run neither costs nor earns.

The external-tools layer turned every flavour of "did not run" into a
penalty:

- no tool installed, or a source directory they cannot read: layer
  score 0.0, counted at its full 0.15 in the blend;
- a tool that timed out or could not be launched: `passed=False`, so a
  rejection in the pass rate and a 0 in `analyze-code`;
- pyroma, which never reads wheels, on a layer that only runs on
  wheels: its "not available" warning cost 2 points on every wheel.

And the source-directory path stored raw dicts in fields typed
`ExternalToolResult | None`, so reading `.available` off them raised.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from miri_py.features.analyze.engine.integrations import (
    ExternalToolResult,
    ToolOutcome,
    ToolStatus,
)
from miri_py.linter.models.layers import ExternalToolsResult
from miri_py.linter.models.report import (
    LAYER_WEIGHT_BEST_PRACTICES,
    LAYER_WEIGHT_CHANGELOG,
    LAYER_WEIGHT_EXTERNAL_TOOLS,
    LAYER_WEIGHT_MIRI_COMPLIANCE,
    LAYER_WEIGHT_QUALITY,
    LAYER_WEIGHT_STANDARD_WHL,
    LinterReport,
)
from miri_py.linter.models.results import PackageInfo
from miri_py.linter.validators.external_tools import (
    ISSUE_PENALTY_POINTS,
    ExternalToolsValidator,
)

pytestmark = pytest.mark.unit

_PASS = ExternalToolResult(passed=True)


def _layer(*tools: ExternalToolResult) -> ExternalToolsResult:
    """An external-tools layer holding up to four tool records.

    Args:
        tools: The records, in the layer's field order.

    Returns:
        The layer result, with its score not yet computed.
    """
    padded = (*tools, None, None, None, None)[:4]
    return ExternalToolsResult(
        is_valid=True,
        score=0.0,
        package_name="demo-pkg",
        package_version="1.0.0",
        package_type="wheel",
        validation_layer="external_tools",
        check_wheel_contents_result=padded[0],
        twine_check_result=padded[1],
        pydistcheck_result=padded[2],
        pyroma_result=padded[3],
    )


def _score(layer: ExternalToolsResult) -> float:
    """The validator's score for a layer.

    Args:
        layer: The layer to score.

    Returns:
        The score.
    """
    return ExternalToolsValidator()._calculate_external_tools_score(layer)


class TestALayerWithNoVerdict:
    """Nothing installed, or nothing that finished, measures nothing."""

    @pytest.mark.parametrize(
        "tool",
        [
            pytest.param(
                ExternalToolResult.not_installed("pip install x"), id="missing"
            ),
            pytest.param(ExternalToolResult.timed_out(1), id="timed-out"),
            pytest.param(ExternalToolResult.execution_failed("boom"), id="crashed"),
        ],
    )
    def test_is_not_measured(self, tool: ExternalToolResult) -> None:
        """The layer says so, and publishes the count that says so.

        Args:
            tool: A record for a tool that reached no verdict.
        """
        layer = _layer(tool, tool, tool, tool)

        assert layer.measured() is False
        assert layer.model_dump()["verdicts_returned"] == 0

    def test_one_verdict_is_enough(self) -> None:
        """The control: a single tool that finished measures the layer."""
        assert _layer(_PASS).measured() is True


class TestTheScoreCountsVerdictsOnly:
    """A tool that never finished is not a tool that failed."""

    def test_a_timeout_beside_a_pass_scores_the_pass(self) -> None:
        """It was 50: one pass over two available tools."""
        layer = _layer(_PASS, ExternalToolResult.timed_out(1))

        assert _score(layer) == 100.0

    def test_a_timeout_is_not_counted_as_failed(self) -> None:
        """`tools_failed` counts rejections, not tools that gave up."""
        layer = _layer(_PASS, ExternalToolResult.execution_failed("boom"))
        layer.update_tool_counts()

        assert layer.tools_failed == 0
        assert layer.tools_passed == 1

    def test_pyroma_refusing_a_wheel_costs_nothing(self) -> None:
        """Every wheel paid 2 points for a tool that cannot read wheels."""
        refused = ExternalToolResult(passed=False, available=False, reason="no")
        layer = _layer(_PASS, None, None, refused)
        layer.add_warning("Pyroma did not run: no")

        assert _score(layer) == 100.0

    def test_a_real_rejection_still_costs(self) -> None:
        """The control: half passing, three findings from the other half.

        The warnings are added as `_warn_issues` adds them, so this
        scores the same before and after: the old penalty counted those
        warnings, the new one counts the findings behind them.
        """
        rejected = ExternalToolResult(passed=False, issues=["a", "b", "c"])
        layer = _layer(_PASS, rejected)
        for issue in rejected.issues:
            layer.add_warning(f"Wheel structure: {issue}")

        assert _score(layer) == 50.0 - 3 * ISSUE_PENALTY_POINTS


class TestAnalyzeCodeAgrees:
    """The other reader of the same records."""

    def test_a_timeout_is_an_error_not_a_zero(self) -> None:
        """It was COMPLETED with score 0, `bool(None)` taken as the verdict."""
        outcome = ToolOutcome.of(ExternalToolResult.timed_out(1))

        assert outcome.status is ToolStatus.ERROR
        assert outcome.ran() is False

    def test_a_rejection_still_completes_at_zero(self) -> None:
        """The control: a tool that said no did run."""
        outcome = ToolOutcome.of(ExternalToolResult(passed=False))

        assert outcome.status is ToolStatus.COMPLETED
        assert outcome.score == 0.0


class TestASourceDirectory:
    """The four tools read wheels only."""

    @staticmethod
    def _validate(tmp_path: Path) -> ExternalToolsResult:
        """Run the layer on a source directory.

        Args:
            tmp_path: The directory to validate.

        Returns:
            The layer result.
        """
        info = PackageInfo(
            name="demo-pkg",
            version="1.0.0",
            path=tmp_path,
            package_type="source",
            size_bytes=0,
        )
        return ExternalToolsValidator().validate(tmp_path, info)

    def test_records_typed_results_that_can_be_read(self, tmp_path: Path) -> None:
        """They were dicts, and `update_tool_counts` raised on them."""
        result = self._validate(tmp_path)
        result.update_tool_counts()

        assert all(isinstance(r, ExternalToolResult) for r in result.tool_results())
        assert result.tools_available == 0
        assert result.measured() is False

    def test_points_at_a_command_that_exists(self, tmp_path: Path) -> None:
        """`miri lint` was removed in 0.7.0."""
        record = self._validate(tmp_path).twine_check_result

        assert record is not None
        assert "miri analyze-code" in record.suggestion


class TestTheBlend:
    """An unmeasured layer is left out and the rest rescaled."""

    def test_an_unmeasured_layer_is_left_out(self, sample_report: LinterReport) -> None:
        """Five layers' weighted mean, not six with a zero among them.

        Args:
            sample_report: Six layers at 80, external tools recording no
                tool, so unmeasured.
        """
        sample_report.standard_whl_result.score = 100.0
        others = (
            LAYER_WEIGHT_MIRI_COMPLIANCE
            + LAYER_WEIGHT_QUALITY
            + LAYER_WEIGHT_BEST_PRACTICES
            + LAYER_WEIGHT_CHANGELOG
        )
        expected = (100.0 * LAYER_WEIGHT_STANDARD_WHL + 80.0 * others) / (
            LAYER_WEIGHT_STANDARD_WHL + others
        )

        assert sample_report.external_tools_result.measured() is False
        assert sample_report.base_score() == pytest.approx(expected)

    def test_a_measured_layer_counts_at_its_weight(
        self, sample_report: LinterReport
    ) -> None:
        """The control: with every layer measured, the plain weighted sum.

        Args:
            sample_report: Six layers at 80.
        """
        sample_report.external_tools_result = _layer(_PASS)
        sample_report.external_tools_result.score = 0.0

        # 80 everywhere else, 0 here at its own weight.
        expected = 80.0 * (1.0 - LAYER_WEIGHT_EXTERNAL_TOOLS)

        assert sample_report.base_score() == pytest.approx(expected)
