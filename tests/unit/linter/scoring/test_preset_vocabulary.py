"""The preset names and `ScoringPreset` are one vocabulary.

`linter/constants/scoring.py` spells all nine of the factory's presets a
second time — three as `SCORING_METHOD_*` constants and six as keys of
`PRESET_DISPLAY_NAMES` — and that file's own comment recorded the risk:
the keys "had to match the factory's preset table with nothing checking
that they did".

They cannot be taken from the enum directly. `linter/scoring/__init__.py`
imports the factory, which imports that constants module, so reaching
`..scoring.base` from there closes an import cycle — mypy does not see
it, the interpreter does immediately. So the agreement is enforced here,
the same arrangement the health profiles use for the same reason.

The three names deliberately *not* in the enum are checked too:
`security_focused`, `documentation_focused` and `miri_compliance` are
advertised in the display table and implemented nowhere, which is why
`SCORING_METHODS_IMPLEMENTED` exists. A caller must never be offered
one.
"""

from __future__ import annotations

import pytest

from miri_py.linter.constants.scoring import (
    PRESET_DISPLAY_NAMES,
    SCORING_METHOD_DISPLAY_NAMES,
    SCORING_METHODS_IMPLEMENTED,
)
from miri_py.linter.scoring.base import ScoringPreset
from miri_py.linter.scoring.factory import ScoringFactory

pytestmark = pytest.mark.unit

MEMBERS = {preset.value for preset in ScoringPreset}
UNIMPLEMENTED = frozenset(
    {"security_focused", "documentation_focused", "miri_compliance"}
)


class TestThePresetNamesMatchTheEnum:
    """Every name here is a member, and every member is named here."""

    @pytest.mark.parametrize("name", sorted(PRESET_DISPLAY_NAMES))
    def test_each_display_key_is_a_preset(self, name: str) -> None:
        """A key naming no preset advertises something unselectable."""
        assert name in MEMBERS

    @pytest.mark.parametrize("name", sorted(SCORING_METHODS_IMPLEMENTED))
    def test_each_implemented_name_is_a_preset(self, name: str) -> None:
        """`SCORING_METHOD_*` are three members spelled again."""
        assert name in MEMBERS

    def test_every_preset_has_a_display_name(self) -> None:
        """The other direction: a member nothing names cannot be offered."""
        named = set(PRESET_DISPLAY_NAMES) | set(SCORING_METHODS_IMPLEMENTED)
        assert not (MEMBERS - named), (
            f"{sorted(MEMBERS - named)} are presets with no display name, so "
            "`selectable()` will not offer them"
        )


class TestTheUnimplementedThreeStayUnoffered:
    """Named, and never selectable."""

    @pytest.mark.parametrize("name", sorted(UNIMPLEMENTED))
    def test_they_are_not_presets(self, name: str) -> None:
        """They are advertised in the display table and built nowhere."""
        assert name not in MEMBERS

    @pytest.mark.parametrize("name", sorted(UNIMPLEMENTED))
    def test_they_are_in_the_display_table_but_not_implemented(self, name: str) -> None:
        """Naming them is not the bug; offering them would be."""
        assert name in SCORING_METHOD_DISPLAY_NAMES
        assert name not in SCORING_METHODS_IMPLEMENTED

    @pytest.mark.parametrize("name", sorted(UNIMPLEMENTED))
    def test_selectable_never_offers_them(self, name: str) -> None:
        """The filtering that `LinterConfig` carried before it was archived.

        Listing the whole display table advertised three methods that
        raise `ValueError` when chosen.
        """
        assert name not in ScoringFactory.selectable()

    def test_everything_selectable_can_actually_be_built(self) -> None:
        """The guard this replaced was worth keeping, so it is checked."""
        for name in ScoringFactory.selectable():
            assert ScoringFactory.create(str(name)) is not None
