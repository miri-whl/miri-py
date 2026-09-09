"""The formula inputs an annex health method declares.

`HealthScore.parameters` was a bare `dict | None`, and the three shapes
were dict literals in the constants module. They have no field in
common, so nothing distinguished them to a reader or a type checker, and
every use was a string subscript — a misspelled key failed at scoring
time rather than where the parameters are declared.

Each method's inputs are a model now, with the numbers as field
defaults beside the bounds they must satisfy. What the report publishes
is unchanged, which the serialisation tests below pin.
"""

from __future__ import annotations

import math

import pytest
from pydantic import ValidationError

from miri_py.linter.checks.constants import HEALTH_METHODS, HEALTH_PROFILES
from miri_py.linter.checks.models import Severity
from miri_py.linter.checks.scoring import (
    DEFAULT_ANNEX,
    DEFAULT_CAPS,
    AnnexParameters,
    ExponentialDecayParameters,
    HealthScore,
    RiskWeightedParameters,
    TieredPenaltyParameters,
    health_score,
)

_NUMERIC = {"LOW": 1, "MINOR": 2, "MEDIUM": 3, "HIGH": 4, "CRITICAL": 5}

# The literals this replaced, kept here so the arithmetic can be
# compared against what it used to be rather than against itself.
_LEGACY_PARAMETERS = {
    "exponential_decay": {"sensitivity_factor": 0.05},
    "tiered_penalty": {
        "escalation_factor": 1.2,
        "caps": {
            "LOW": 5.0,
            "MINOR": 10.0,
            "MEDIUM": 25.0,
            "HIGH": 40.0,
            "CRITICAL": 60.0,
        },
    },
    "risk_weighted": {"risk_threshold": 100.0, "frequency_weight": 1.0},
}

_COUNT_CASES = [
    {"LOW": 3},
    {"CRITICAL": 2},
    {"LOW": 1, "MINOR": 2, "MEDIUM": 3, "HIGH": 1, "CRITICAL": 1},
    {"HIGH": 12},
    {"MINOR": 7, "MEDIUM": 4},
]


def _legacy_score(
    method: str, counts: dict[str, int], weights: dict[str, float]
) -> float:
    """The arithmetic as the dict-subscripting version computed it.

    Args:
        method: The health method.
        counts: Violations per severity name.
        weights: The profile's weight per severity name.

    Returns:
        The score, rounded as the result rounds it.
    """
    params = _LEGACY_PARAMETERS.get(method) or {}
    if method == "weighted_linear":
        penalty = sum(weights[n] * c for n, c in counts.items())
        return round(max(0.0, 100.0 - penalty), 2)
    if method == "exponential_decay":
        weighted = sum((_NUMERIC[n] ** 2) * c for n, c in counts.items())
        return round(100.0 * math.exp(-params["sensitivity_factor"] * weighted), 2)
    if method == "tiered_penalty":
        penalty = 0.0
        for name, count in counts.items():
            tier = sum(
                weights[name] * (params["escalation_factor"] ** i) for i in range(count)
            )
            penalty += min(tier, params["caps"][name])
        return round(max(0.0, 100.0 - penalty), 2)
    risk = sum(
        (_NUMERIC[n] ** 3) * c * params["frequency_weight"] for n, c in counts.items()
    )
    return round(100.0 / (1.0 + risk / params["risk_threshold"]), 2)


class TestArithmeticUnchanged:
    """The models must not move a single score."""

    @pytest.mark.parametrize("profile", sorted(HEALTH_PROFILES))
    @pytest.mark.parametrize("method", sorted(HEALTH_METHODS))
    @pytest.mark.parametrize("counts", _COUNT_CASES)
    def test_matches_the_dict_version(
        self,
        monkeypatch: pytest.MonkeyPatch,
        profile: str,
        method: str,
        counts: dict[str, int],
    ) -> None:
        """Every profile × method × count case scores identically."""
        monkeypatch.setattr(
            "miri_py.linter.checks.scoring._severity_counts",
            lambda _outcomes: dict(counts),
        )

        computed = health_score([], profile=profile, method=method).score

        assert computed == pytest.approx(
            _legacy_score(method, counts, HEALTH_PROFILES[profile])
        )


class TestPublishedShape:
    """`parameters` travels with every annex score, unchanged."""

    def test_baseline_declares_none(self) -> None:
        """weighted_linear takes no parameters and publishes null."""
        assert health_score([], method="weighted_linear").parameters is None

    @pytest.mark.parametrize(
        ("method", "expected"),
        sorted((m, p) for m, p in _LEGACY_PARAMETERS.items()),
    )
    def test_annex_shape_is_byte_identical(
        self, method: str, expected: dict[str, object]
    ) -> None:
        """The JSON is what the dict literals produced."""
        published = health_score([], method=method).model_dump(mode="json")

        assert published["parameters"] == expected

    def test_subclass_fields_survive_serialisation(self) -> None:
        """`SerializeAsAny` is why the fields are not dropped.

        `parameters` is declared as the base, which has no fields;
        pydantic serialises by the declared type unless told otherwise,
        so without it every annex score would publish an empty object.
        """
        score = HealthScore(
            score=90.0,
            method="risk_weighted",
            profile="balanced@1",
            violation_count=1,
            parameters=RiskWeightedParameters(),
        )

        assert score.model_dump(mode="json")["parameters"] == {
            "risk_threshold": 100.0,
            "frequency_weight": 1.0,
        }


class TestDefaults:
    """Which methods declare parameters, and what they are."""

    def test_baseline_has_no_entry(self) -> None:
        """The absence is deliberate, not an omission."""
        assert "weighted_linear" not in DEFAULT_ANNEX

    def test_every_other_method_has_one(self) -> None:
        """No annex method can score without declaring its inputs."""
        annex = set(HEALTH_METHODS) - {"weighted_linear"}

        assert annex == set(DEFAULT_ANNEX)

    def test_each_default_is_the_right_model(self) -> None:
        """The map's values are the per-method models."""
        assert isinstance(
            DEFAULT_ANNEX["exponential_decay"], ExponentialDecayParameters
        )
        assert isinstance(DEFAULT_ANNEX["tiered_penalty"], TieredPenaltyParameters)
        assert isinstance(DEFAULT_ANNEX["risk_weighted"], RiskWeightedParameters)

    def test_all_are_annex_parameters(self) -> None:
        """One base, so the result field can name a single type."""
        assert all(isinstance(p, AnnexParameters) for p in DEFAULT_ANNEX.values())


class TestCaps:
    """The tiered-penalty caps, keyed by severity."""

    def test_every_severity_is_capped(self) -> None:
        """The caps cover the severity vocabulary exactly."""
        assert set(DEFAULT_CAPS) == set(Severity)

    def test_cap_for_reads_by_severity(self) -> None:
        """Lookup is by enum member, not by a bare string."""
        params = TieredPenaltyParameters()

        assert params.cap_for(Severity.CRITICAL) == 60.0
        assert params.cap_for(Severity.LOW) == 5.0

    def test_an_uncapped_severity_contributes_nothing(self) -> None:
        """A missing cap is zero rather than an unbounded penalty."""
        params = TieredPenaltyParameters(caps={Severity.LOW: 5.0})

        assert params.cap_for(Severity.CRITICAL) == 0.0


class TestBounds:
    """The fields carry the constraints the dicts could not."""

    def test_sensitivity_must_be_positive(self) -> None:
        """A zero factor would make the decay method constant."""
        with pytest.raises(ValidationError):
            ExponentialDecayParameters(sensitivity_factor=0.0)

    def test_escalation_cannot_shrink(self) -> None:
        """Escalation below 1 would make repeats cost less."""
        with pytest.raises(ValidationError):
            TieredPenaltyParameters(escalation_factor=0.5)

    def test_risk_threshold_must_be_positive(self) -> None:
        """Zero would divide by zero in the risk formula."""
        with pytest.raises(ValidationError):
            RiskWeightedParameters(risk_threshold=0.0)

    def test_parameters_are_frozen(self) -> None:
        """A declared formula input cannot be edited after the fact."""
        with pytest.raises(ValidationError):
            RiskWeightedParameters().risk_threshold = 5.0
