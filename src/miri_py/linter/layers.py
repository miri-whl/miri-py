"""The six validation layers, named once.

Four modules carried their own table of these, keyed four different
ways — by short key in the console's breakdown, by result attribute in
the CLI's issue walk, by display name in the tool-family lookup, and by
a longer display name in the console's panels. Nothing tied them
together, and they had already drifted: layer 1 is "Standard WHL" in two
tables and "Standard WHL Compliance" in a third, layer 3 is "Quality
Assessment" in one and "SDK Quality Assessment" in another.

That drift is one call away from a wrong answer. `tool_family` keys on
the short form, so a finding carrying a panel heading instead of a table
label is attributed to Third-party rather than to the layer that raised
it. It works today only because the single caller happens to pass the
short form.

Both names are kept rather than reconciled: the table column is terse on
purpose and the panel heading is descriptive on purpose, and collapsing
them would change rendered output to make a point about tidiness.
"""

from __future__ import annotations

from enum import Enum


class ValidationLayer(Enum):
    """One layer of the legacy six-layer `miri lint` pipeline.

    Attributes:
        key: The short token the violation analyser groups by.
        label: The terse name, used in tables and in tool-family
            attribution.
        heading: The descriptive name, used as a panel title.
        attribute: The field on `LinterReport` carrying this layer's
            result.
    """

    STANDARD_WHL = (
        "standard",
        "Standard WHL",
        "Standard WHL Compliance",
        "standard_whl_result",
    )
    EXTERNAL_TOOLS = (
        "external",
        "External Tools",
        "External Tools",
        "external_tools_result",
    )
    MIRI_COMPLIANCE = (
        "miri",
        "MIRI Compliance",
        "MIRI Standard Compliance",
        "miri_compliance_result",
    )
    QUALITY_ASSESSMENT = (
        "quality",
        "Quality Assessment",
        "SDK Quality Assessment",
        "quality_assessment_result",
    )
    BEST_PRACTICES = (
        "practices",
        "Best Practices",
        "Best Practices",
        "best_practices_result",
    )
    CHANGELOG = (
        "changelog",
        "Changelog",
        "Changelog",
        "changelog_result",
    )

    def __init__(self, key: str, label: str, heading: str, attribute: str) -> None:
        """Attach this layer's four names.

        Args:
            key: The short grouping token.
            label: The terse display name.
            heading: The descriptive display name.
            attribute: The `LinterReport` field holding its result.
        """
        self.key = key
        self.label = label
        self.heading = heading
        self.attribute = attribute

    def log_name(self) -> str:
        """What the run log calls this layer.

        Five `VALIDATION_LAYER_*` constants carried this — a fifth name
        per layer beside the key, the two display names and the
        attribute — and every one of them was exactly the attribute
        without its `_result` suffix, so it was derivable and declared.

        There were five for six layers. The changelog layer logged a
        hand-written sentence instead, which is what a vocabulary
        spelled at call sites does when a member is added: the new one
        does not get the treatment, and nothing says so.

        Returns:
            The layer's log name, e.g. `standard_whl`.
        """
        return self.attribute.removesuffix("_result")

    @classmethod
    def for_key(cls, key: str) -> ValidationLayer | None:
        """The layer a grouping token names.

        Args:
            key: The short token, as the violation analyser records it.

        Returns:
            The layer, or None for a token no layer claims — which the
            console renders by title-casing rather than by guessing.
        """
        return next((layer for layer in cls if layer.key == key), None)

    @classmethod
    def for_label(cls, label: str) -> ValidationLayer | None:
        """The layer a display name belongs to, terse or descriptive.

        Both spellings resolve, because a caller holding a panel heading
        and a caller holding a table label are asking the same question.

        Args:
            label: Either display name.

        Returns:
            The layer, or None when the name belongs to no layer.
        """
        return next(
            (layer for layer in cls if label in (layer.label, layer.heading)), None
        )
