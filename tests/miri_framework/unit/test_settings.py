"""What each scoring method needs configured.

`ScoringConfig.parameters` is a `dict[str, Any]`, so every method read
its settings back with string keys — and each also carried a
`validate_config` that hand-rolled, in about fifteen lines, exactly what
a model declares: a key is present, its value is a number, the number is
non-negative or positive. Four copies of that, one per method, and the
`Any` those reads produced is why two `calculate_score` methods returned
`Any` from a function declared to return `float`.

`base_weights`, `escalation_factors` and `caps` are three parallel
five-key mappings with the same constraint, so one model describes all
three.
"""

from __future__ import annotations

import pytest
from pydantic import ValidationError

from miri_framework.scoring.base import (
    ScoringResult,
    ViolationCount,
    ViolationSeverity,
)
from miri_framework.scoring.factory import ScoringFactory
from miri_framework.scoring.settings import (
    FREQUENCY_ONE_TIME,
    ExponentialDecaySettings,
    FrequencyWeights,
    RiskWeightedSettings,
    SeverityWeights,
    TieredPenaltySettings,
    WeightedLinearSettings,
)

_WEIGHTS = {"low": 1.0, "minor": 2.0, "medium": 5.0, "high": 12.0, "critical": 30.0}


class TestSeverityWeights:
    """One number per severity, and what it costs."""

    def test_reads_by_severity(self) -> None:
        """Lookup is by enum member, not by a lowercased name."""
        weights = SeverityWeights.model_validate(_WEIGHTS)

        assert weights.for_severity(ViolationSeverity.LOW) == 1.0
        assert weights.for_severity(ViolationSeverity.CRITICAL) == 30.0

    @pytest.mark.parametrize("severity", list(ViolationSeverity))
    def test_every_severity_has_a_weight(self, severity: ViolationSeverity) -> None:
        """No severity can be missing one."""
        weights = SeverityWeights.model_validate(_WEIGHTS)

        assert weights.for_severity(severity) > 0

    def test_penalty_matches_the_old_expression(self) -> None:
        """Σ(count_i × weight_i), which the caller used to spell out."""
        weights = SeverityWeights.model_validate(_WEIGHTS)
        violations = ViolationCount(low=1, minor=2, medium=3, high=1, critical=1)

        assert weights.penalty_for(violations) == pytest.approx(
            1 * 1.0 + 2 * 2.0 + 3 * 5.0 + 1 * 12.0 + 1 * 30.0
        )

    def test_no_violations_costs_nothing(self) -> None:
        """An empty count deducts zero."""
        weights = SeverityWeights.model_validate(_WEIGHTS)

        assert weights.penalty_for(ViolationCount()) == 0.0

    def test_a_missing_weight_is_rejected(self) -> None:
        """What the five-key loop raised on."""
        with pytest.raises(ValidationError):
            SeverityWeights.model_validate({"low": 1.0})

    def test_a_negative_weight_is_rejected(self) -> None:
        """The non-negative check, declared."""
        with pytest.raises(ValidationError):
            SeverityWeights.model_validate({**_WEIGHTS, "low": -1.0})

    def test_a_non_numeric_weight_is_rejected(self) -> None:
        """The isinstance check, declared."""
        with pytest.raises(ValidationError):
            SeverityWeights.model_validate({**_WEIGHTS, "low": "heavy"})

    def test_validation_error_is_a_value_error(self) -> None:
        """Callers catching ValueError still catch it.

        The hand-rolled checks raised ValueError; pydantic's
        ValidationError subclasses it, so the contract is unchanged.
        """
        assert issubclass(ValidationError, ValueError)


class TestFrequencyWeights:
    """How recurrence multiplies risk."""

    def test_known_frequencies(self) -> None:
        """Each declared name reads its own weight."""
        weights = FrequencyWeights(one_time=1.0, recurring=1.5, systemic=2.0)

        assert weights.for_frequency("recurring") == 1.5
        assert weights.for_frequency("systemic") == 2.0

    def test_an_unknown_frequency_falls_back(self) -> None:
        """`.get(x, freq["one_time"])`, which the call site did."""
        weights = FrequencyWeights(one_time=1.0, recurring=1.5, systemic=2.0)

        assert weights.for_frequency("banana") == weights.one_time
        assert weights.for_frequency(FREQUENCY_ONE_TIME) == 1.0

    def test_a_zero_weight_is_rejected(self) -> None:
        """These must be positive, not merely non-negative."""
        with pytest.raises(ValidationError):
            FrequencyWeights(one_time=0.0, recurring=1.0, systemic=1.0)


class TestMethodSettings:
    """Each method's own shape."""

    def test_weighted_linear(self) -> None:
        """One weights mapping."""
        settings = WeightedLinearSettings.model_validate({"weights": _WEIGHTS})

        assert settings.weights.critical == 30.0

    def test_exponential_decay_bounds(self) -> None:
        """Positive, and not above the bound the check enforced."""
        assert ExponentialDecaySettings(sensitivity_factor=0.05)

        with pytest.raises(ValidationError):
            ExponentialDecaySettings(sensitivity_factor=0.0)
        with pytest.raises(ValidationError):
            ExponentialDecaySettings(sensitivity_factor=1.5)

    def test_tiered_penalty_shares_one_shape(self) -> None:
        """Three parallel mappings, one model."""
        settings = TieredPenaltySettings.model_validate(
            {
                "base_weights": _WEIGHTS,
                "escalation_factors": _WEIGHTS,
                "caps": _WEIGHTS,
            }
        )

        assert isinstance(settings.base_weights, SeverityWeights)
        assert isinstance(settings.escalation_factors, SeverityWeights)
        assert isinstance(settings.caps, SeverityWeights)

    def test_risk_weighted(self) -> None:
        """A threshold and the frequency weights."""
        settings = RiskWeightedSettings.model_validate(
            {
                "risk_threshold": 100.0,
                "frequency_weights": {
                    "one_time": 1.0,
                    "recurring": 1.5,
                    "systemic": 2.0,
                },
            }
        )

        assert settings.risk_threshold == 100.0
        assert settings.frequency_weights.systemic == 2.0

    def test_a_zero_threshold_is_rejected(self) -> None:
        """It divides, so it cannot be zero."""
        with pytest.raises(ValidationError):
            RiskWeightedSettings.model_validate(
                {
                    "risk_threshold": 0.0,
                    "frequency_weights": {
                        "one_time": 1.0,
                        "recurring": 1.0,
                        "systemic": 1.0,
                    },
                }
            )


class TestEveryPresetStillScores:
    """The shipped configurations, end to end."""

    _CASES = [
        ViolationCount(),
        ViolationCount(low=3),
        ViolationCount(critical=2),
        ViolationCount(low=1, minor=2, medium=3, high=1, critical=1),
        ViolationCount(high=12),
    ]

    @pytest.mark.parametrize("preset", sorted(ScoringFactory._preset_configs))
    def test_preset_scores_in_range(self, preset: str) -> None:
        """Every preset parses its settings and scores every case."""
        scorer = ScoringFactory.create_preset(preset)

        for violations in self._CASES:
            score = scorer.calculate_score(violations)

            assert isinstance(score, float)
            assert 0.0 <= score <= 100.0

    @pytest.mark.parametrize("preset", sorted(ScoringFactory._preset_configs))
    def test_a_clean_package_scores_full_marks(self, preset: str) -> None:
        """No violations deducts nothing, under every method."""
        assert ScoringFactory.create_preset(preset).calculate_score(
            ViolationCount()
        ) == pytest.approx(100.0)

    @pytest.mark.parametrize("method", sorted(ScoringFactory.get_available_methods()))
    def test_explain_returns_a_model(self, method: str) -> None:
        """`explain_score` was a dict literal read back by eight keys."""
        scorer = ScoringFactory.create_method(method)
        explanation = scorer.explain_score(ViolationCount(low=1, critical=1))
        result = ScoringResult.from_explanation(explanation)

        assert explanation.method
        assert result.quality_level
        assert result.final_score == explanation.final_score
