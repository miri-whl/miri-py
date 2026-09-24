"""Where a finding says it came from.

`_get_source` returned a rule id only from inside `if match:`, with
nothing after the chain — so a message carrying a marker whose pattern
did not match fell off the end and returned None, against a declared
`str`. Two shapes did that: a malformed MIRI marker and a `[PEP` with
no digits after it. The None reached a Rich table cell.

The chain also reached nesting depth 11, the deepest function in the
package, which is how the missing return stayed invisible.
"""

from __future__ import annotations

import pytest

from miri_py.cli.commands.finding_source import (
    LAYERS,
    MIRI_RULES_REFERENCE,
    RULE_MARKERS,
    TOOLS,
    ToolSource,
    _get_reference,
    _get_source,
    _rule_id_in,
)
from miri_py.linter.layers import ValidationLayer


class TestRuleIds:
    """Findings that name a rule."""

    @pytest.mark.parametrize(
        ("message", "expected"),
        [
            ("[MIRI-PY-001] something", "MIRI-PY-001"),
            ("[FILE-008] something", "MIRI FILE-008"),
            ("[STRUCT-002] something", "MIRI STRUCT-002"),
            ("[PEP427] something", "PEP 427"),
        ],
    )
    def test_rule_id_is_extracted(self, message: str, expected: str) -> None:
        """The id is read out of the brackets."""
        assert _rule_id_in(message) == expected

    @pytest.mark.parametrize(
        "message", ["[MIRI-x] malformed", "[PEP] no digits", "no marker at all"]
    )
    def test_unrecognised_marker_yields_no_id(self, message: str) -> None:
        """A marker whose pattern does not match reports no id."""
        assert _rule_id_in(message) == ""


class TestSourceAlwaysAString:
    """The defect: a marker that did not match returned None."""

    @pytest.mark.parametrize(
        "message",
        [
            "[MIRI-x] malformed marker",
            "[PEP] no digits",
            "[FILE-] nothing after the dash",
            "[STRUCT-] nothing after the dash",
        ],
    )
    def test_malformed_marker_falls_back(self, message: str) -> None:
        """These four returned None before; every one is a string now."""
        source = _get_source(message, "Quality Assessment")

        assert isinstance(source, str)
        assert source == "Quality Assessment"

    def test_a_matching_rule_still_wins(self) -> None:
        """A recognised rule id is preferred over the layer name."""
        assert _get_source("[MIRI-PY-001] x", "Quality") == "MIRI-PY-001"

    def test_tool_named_in_the_message(self) -> None:
        """A tool that names itself is reported by name."""
        assert _get_source("bandit found something", "Quality") == "bandit"
        assert _get_source("twine check failed", "Quality") == "twine check"

    def test_layer_with_its_own_name(self) -> None:
        """Two layers report under a name of their own."""
        assert _get_source("plain message", "Standard WHL") == "WHL Standard"
        assert _get_source("plain message", "Changelog") == "MIRI Changelog"

    def test_layer_without_one_reports_itself(self) -> None:
        """Anything else falls back to the layer's own name."""
        assert _get_source("plain message", "Best Practices") == "Best Practices"

    def test_a_malformed_marker_no_longer_hides_a_tool(self) -> None:
        """The chain was elif, so a marker suppressed tool matching.

        A message with an unmatched marker returned None instead of
        looking at the rest of the text.
        """
        assert _get_source("[MIRI-x] mypy said so", "Quality") == "mypy"


class TestOneVocabularyForBoth:
    """`_get_source` and `_get_reference` read the same tables.

    They were two chains over one closed set: the same four markers, the
    same six tool words and the same two layer names, listed once in
    each. A tool renamed in one and not the other would report its name
    from one function and its URL from the other.
    """

    @pytest.mark.parametrize("tool", list(TOOLS))
    def test_every_tool_answers_both_questions(self, tool: ToolSource) -> None:
        """A tool that names itself yields its name and its reference."""
        message = f"the {tool.marker} run failed"

        assert _get_source(message, "Quality") == tool.name
        assert _get_reference(message, "Quality") == tool.reference

    @pytest.mark.parametrize("layer", sorted(LAYERS, key=lambda item: item.label))
    def test_every_named_layer_answers_both(self, layer: ValidationLayer) -> None:
        """A layer with its own name yields it and its reference."""
        source = LAYERS[layer]

        assert _get_source("plain message", layer.label) == source.name
        assert _get_reference("plain message", layer.label) == source.reference

    @pytest.mark.parametrize("layer", sorted(LAYERS, key=lambda item: item.label))
    def test_both_spellings_of_a_layer_answer_alike(
        self, layer: ValidationLayer
    ) -> None:
        """A panel heading and a table label name the same layer.

        They were separate strings in separate modules, and had already
        drifted: "Standard WHL" against "Standard WHL Compliance". The
        lookup keyed on the terse one, so a caller holding the heading
        was attributed to Third-party.
        """
        source = LAYERS[layer]

        assert _get_source("plain message", layer.heading) == source.name
        assert _get_reference("plain message", layer.heading) == source.reference

    def test_markers_are_shared(self) -> None:
        """One list of rule markers drives both functions."""
        for marker in RULE_MARKERS:
            message = f"{marker}X-1] something"

            assert _get_reference(message, "Quality") == MIRI_RULES_REFERENCE

    def test_tool_markers_are_distinct(self) -> None:
        """No tool's marker is a substring of another's.

        Matching is by substring in a lowercased message, so an
        overlapping marker would make the first entry shadow the second.
        """
        markers = [tool.marker for tool in TOOLS]

        for marker in markers:
            others = [m for m in markers if m != marker]
            assert not any(
                marker in other for other in others
            ), f"{marker!r} is contained in another marker"


class TestReferences:
    """Where a finding points."""

    def test_pep_number_is_padded(self) -> None:
        """PEP 427 is pep-0427, not pep-427."""
        assert _get_reference("[PEP427] x", "Quality") == "peps.python.org/pep-0427"

    def test_a_four_digit_pep_is_unchanged(self) -> None:
        """Padding does not truncate an already-wide number."""
        assert _get_reference("[PEP8000] x", "Quality") == "peps.python.org/pep-8000"

    def test_pep_without_a_number_falls_back_to_the_index(self) -> None:
        """A bare marker still points somewhere useful."""
        assert _get_reference("[PEP] x", "Quality") == "peps.python.org"

    def test_unknown_layer_gets_the_default(self) -> None:
        """Anything unrecognised points at the standard itself."""
        assert _get_reference("plain", "Best Practices") == "miri-whl.github.io"
