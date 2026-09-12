"""What a scoring config carries, and what it refuses."""

import pytest

from miri_py.linter.constants.scoring import (
    SCORING_METHOD_DISPLAY_NAMES,
    SCORING_METHODS_IMPLEMENTED,
)
from miri_py.linter.scoring.base import (
    NoSettings,
    ScoringConfig,
    ScoringMethodName,
    ScoringPreset,
    ViolationCount,
)
from miri_py.linter.scoring.factory import ScoringFactory
from miri_py.linter.scoring.methods import TieredPenaltySystem
from miri_py.linter.scoring.settings import TieredPenaltySettings


@pytest.mark.unit
class TestConfigCarriesSettings:
    """The config holds a settings model, not a bag of keys."""

    def test_a_shipped_method_carries_its_own_settings(self):
        """Each builder puts the method's settings type in the config."""
        config = ScoringFactory._get_tiered_penalty_config()
        assert isinstance(config.parameters, TieredPenaltySettings)

    def test_a_method_refuses_another_method_s_settings(self):
        """This used to be a KeyError inside the score calculation.

        `parameters` was a `dict[str, Any]` read with a bare `[]`, so a
        config built without the settings a method needs failed halfway
        through scoring rather than when it was built.
        """
        config = ScoringConfig(
            method_name=ScoringMethodName.TIERED_PENALTY,
            description="Wrong settings",
            parameters=NoSettings(),
        )
        with pytest.raises(ValueError, match="TieredPenaltySettings"):
            TieredPenaltySystem(config)


@pytest.mark.unit
class TestPresetsResolve:
    """A preset a caller can name is a preset that runs."""

    def test_every_preset_is_recognised_as_one(self):
        """`is_preset` replaces a literal list of three of the nine."""
        for preset in ScoringPreset:
            assert ScoringFactory.is_preset(preset)

    def test_every_preset_scores(self):
        """All nine build and produce a score."""
        violations = ViolationCount(low=3, minor=2, medium=2, high=1, critical=1)
        for preset in ScoringPreset:
            score = ScoringFactory.create_preset(preset).calculate_score(violations)
            assert 0.0 <= score <= 100.0

    def test_the_industry_presets_do_not_all_score_alike(self):
        """Six presets used to collapse onto the balanced fallback."""
        violations = ViolationCount(low=3, minor=2, medium=2, high=1, critical=1)
        balanced = ScoringFactory.create_preset(
            ScoringPreset.PACKAGE_QUALITY_BALANCED
        ).calculate_score(violations)
        strict = ScoringFactory.create_preset(
            ScoringPreset.NIST_COMPLIANCE
        ).calculate_score(violations)
        assert strict != balanced


@pytest.mark.unit
class TestAdvertisedMethodsExist:
    """Nothing is offered that cannot be selected."""

    def test_every_advertised_method_can_be_created(self):
        """The listing merged in three names implemented nowhere.

        Asked through `LinterConfig` until that model was archived for
        configuring nothing; the filtering it carried is about the
        factory and moved there with it.
        """
        for name in ScoringFactory.selectable():
            ScoringFactory.create(name)

    def test_the_unimplemented_names_are_recorded_as_such(self):
        """They stay named, and stay out of the listing."""
        unimplemented = set(SCORING_METHOD_DISPLAY_NAMES) - SCORING_METHODS_IMPLEMENTED
        assert unimplemented == {
            "security_focused",
            "documentation_focused",
            "miri_compliance",
        }
        assert not unimplemented & set(ScoringFactory.selectable())


@pytest.mark.unit
class TestMethodsNameThemselves:
    """The registry listing reports each method's own name."""

    def test_names_come_from_the_methods_not_the_keys(self):
        """The temporary config carried no settings, so every method
        raised, the bare `except` swallowed it, and the answer was
        always the title-cased registry key."""
        names = ScoringFactory.get_available_methods()
        assert names[ScoringMethodName.WEIGHTED_LINEAR] == (
            "Weighted Linear Deduction"
        )
        assert names[ScoringMethodName.RISK_WEIGHTED] == (
            "Risk-Weighted Composite Score"
        )
