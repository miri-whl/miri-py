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

from miri_py.cli.commands.lint_cmd import _get_source, _rule_id_in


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
