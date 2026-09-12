"""One statement of the severity names, checked rather than assumed.

`Severity` owns the vocabulary. Three health profiles in
`checks/constants.py` spell the same five names again as dict keys, and
they cannot import the enum — `models` imports `constants`, so the
dependency only runs one way, which the module already records.

That leaves the agreement unenforced, and it is exactly the shape that
produced four spellings of the verdict words: a vocabulary with no
single owner, agreeing by luck. A fourth profile with `"CRITCAL"` would
score every violation of that severity at zero and nothing would say so.
"""

from __future__ import annotations

import pytest

from miri_py.linter.checks.constants import DEFAULT_HEALTH_PROFILE, HEALTH_PROFILES
from miri_py.linter.checks.models import Severity


@pytest.mark.unit
class TestSeverityVocabulary:
    """The names in the profiles are the names in the enum."""

    @pytest.mark.parametrize("profile", sorted(HEALTH_PROFILES))
    def test_a_profile_names_every_severity_and_no_others(self, profile: str):
        """A misspelling would weight that severity at zero, silently."""
        assert set(HEALTH_PROFILES[profile]) == {s.value for s in Severity}

    @pytest.mark.parametrize("profile", sorted(HEALTH_PROFILES))
    def test_every_weight_is_usable(self, profile: str):
        """A weight of zero or below would make a violation free."""
        assert all(weight > 0 for weight in HEALTH_PROFILES[profile].values())

    @pytest.mark.parametrize("profile", sorted(HEALTH_PROFILES))
    def test_weights_rise_with_severity(self, profile: str):
        """A profile that inverts the order is a profile, not a typo.

        Pinned because the three shipped profiles differ only in scale —
        a future one that does not rise with severity is a deliberate
        design decision and should have to say so here.
        """
        weights = HEALTH_PROFILES[profile]
        ordered = sorted(Severity, key=lambda s: s.numeric)
        values = [weights[s.value] for s in ordered]
        assert values == sorted(values), (profile, values)

    def test_the_default_profile_exists(self):
        """A default naming an absent profile would fail at score time."""
        assert DEFAULT_HEALTH_PROFILE in HEALTH_PROFILES

    def test_the_numeric_scale_covers_every_severity(self):
        """`Severity.numeric` answered from a table that was duplicated.

        `scoring.py` carried its own string-keyed copy of the same five
        numbers until it was removed in favour of this property.
        """
        assert {s.numeric for s in Severity} == set(range(1, len(Severity) + 1))
