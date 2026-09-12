"""The six layers are named in one place.

Four modules carried their own table of these, keyed four different
ways — short key, result attribute, terse display name, descriptive
display name — and they had drifted: layer 1 was "Standard WHL" in two
tables and "Standard WHL Compliance" in a third.

The drift was one call away from a wrong answer. `tool_family` keyed on
the terse form, so a finding carrying a panel heading was attributed to
Third-party rather than to the layer that raised it. It never fired only
because the single caller happened to pass the terse form.
"""

from __future__ import annotations

import pytest

from miri_py.linter.layers import ValidationLayer
from miri_py.linter.models.report import LinterReport


@pytest.mark.unit
class TestLayerVocabulary:
    """Every name a layer has, and nothing that has no layer."""

    def test_there_are_six_layers(self):
        """`miri lint` is the six-layer engine; a seventh is a decision."""
        assert len(list(ValidationLayer)) == 6

    @pytest.mark.parametrize("layer", list(ValidationLayer), ids=lambda x: x.key)
    def test_the_result_attribute_exists_on_the_report(
        self, layer: ValidationLayer
    ):
        """A renamed field would otherwise fail at render, not here.

        The CLI reaches these by `getattr`, which returns nothing useful
        for a name that has moved — so the attribute being real is the
        thing worth checking, and checking it here rather than in front
        of a user.
        """
        assert layer.attribute in LinterReport.model_fields, layer

    @pytest.mark.parametrize("layer", list(ValidationLayer), ids=lambda x: x.key)
    def test_a_layer_is_found_by_either_display_name(
        self, layer: ValidationLayer
    ):
        """The terse and descriptive spellings name one layer."""
        assert ValidationLayer.for_label(layer.label) is layer
        assert ValidationLayer.for_label(layer.heading) is layer

    @pytest.mark.parametrize("layer", list(ValidationLayer), ids=lambda x: x.key)
    def test_a_layer_is_found_by_its_grouping_key(self, layer: ValidationLayer):
        """The console groups violations by this token."""
        assert ValidationLayer.for_key(layer.key) is layer

    def test_the_keys_are_distinct(self):
        """Two layers sharing a key would silently merge their counts."""
        keys = [layer.key for layer in ValidationLayer]
        assert len(set(keys)) == len(keys), keys

    def test_the_display_names_are_distinct(self):
        """Two layers sharing a name could not be told apart downstream."""
        labels = [layer.label for layer in ValidationLayer]
        assert len(set(labels)) == len(labels), labels

    def test_an_unknown_name_resolves_to_nothing(self):
        """Guessing would be worse than answering "no such layer"."""
        assert ValidationLayer.for_label("Not A Layer") is None
        assert ValidationLayer.for_key("nope") is None
