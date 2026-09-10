"""The two report derivations that were written twice each.

Both replaced near-duplicates that had already drifted — one silently,
one by design — so both tests assert the *difference* as much as the
behaviour.
"""

from __future__ import annotations

import pytest

from miri_py.core.models import ValidationResult


def _result(**kwargs) -> ValidationResult:
    """A compliance result with the required fields filled in.

    `is_compliant` defaulted to True regardless of the errors passed in,
    which every one of the model's eighteen production construction
    sites derives from `errors` — so this built a state the codebase
    never produces, and the model now refuses.

    Args:
        **kwargs: Field overrides.

    Returns:
        The result.
    """
    defaults = {
        "is_compliant": not kwargs.get("errors"),
        "compliance_level": "full" if not kwargs.get("errors") else "partial",
    }
    return ValidationResult(**{**defaults, **kwargs})


class TestLabelled:
    """The divergence that was buried in a copy, now a named argument."""

    @pytest.mark.unit
    def test_every_message_is_tagged_with_its_source(self) -> None:
        """A caller folding many files' results needs to know which failed."""
        labelled = _result(
            errors=["bad shape"], warnings=["odd"], suggestions=["consider"]
        ).labelled("lifecycle.json")

        assert labelled.errors == ["lifecycle.json: bad shape"]
        assert "lifecycle.json: odd" in labelled.warnings

    @pytest.mark.unit
    def test_suggestions_always_arrive_as_warnings(self) -> None:
        """They are advice; no caller has wanted them separately."""
        labelled = _result(suggestions=["consider X"]).labelled("f.json")

        assert labelled.errors == []
        assert labelled.warnings == ["f.json suggestion: consider X"]

    @pytest.mark.unit
    def test_an_optional_files_errors_downgrade_to_warnings(self) -> None:
        """The difference that lived between two copies forty lines apart.

        A required file's schema failure is fatal; an optional file's is
        not. Both call sites ran the same three loops and differed in one
        line, which is exactly the kind of intentional divergence that
        reads as a copy-paste slip — and would have been "fixed" by
        anyone tidying up.
        """
        result = _result(errors=["bad shape"], warnings=["odd"])

        required = result.labelled("api-graph.json")
        optional = result.labelled("api-graph.json", errors_as_warnings=True)

        assert required.errors == ["api-graph.json: bad shape"]
        assert optional.errors == [], "an optional file's failure is not fatal"
        assert "api-graph.json: bad shape" in optional.warnings
        assert set(required.errors + required.warnings) == set(optional.warnings)


class TestMessageGroups:
    """Two renderers had three near-identical blocks each."""

    @pytest.mark.unit
    def test_empty_groups_are_omitted(self) -> None:
        """The `if the list is non-empty` each renderer was doing itself."""
        groups = _result(errors=["e"], suggestions=["s"]).message_groups()

        assert [group.label for group in groups] == ["Errors", "Suggestions"]

    @pytest.mark.unit
    def test_the_order_is_the_owners_not_the_renderers(self) -> None:
        """Severity order is a property of the result, not of a report."""
        groups = _result(
            errors=["e"], warnings=["w"], suggestions=["s"]
        ).message_groups()

        assert [group.label for group in groups] == [
            "Errors",
            "Warnings",
            "Suggestions",
        ]

    @pytest.mark.unit
    def test_a_clean_result_has_no_groups(self) -> None:
        """So a renderer emits nothing rather than three empty headings."""
        assert _result().message_groups() == []

    @pytest.mark.unit
    def test_the_icon_and_heading_cannot_disagree(self) -> None:
        """Both derive from one severity, so there is no pair to mismatch.

        They were two independent fields, which is a state where a
        caller can construct a group labelled Errors wearing the
        suggestion icon.
        """
        groups = _result(errors=["e"], warnings=["w"]).message_groups()

        assert [(group.icon, group.label) for group in groups] == [
            ("❌", "Errors"),
            ("⚠", "Warnings"),
        ]

    @pytest.mark.unit
    def test_positions_start_at_one(self) -> None:
        """Renderers were calling `enumerate(..., 1)` themselves.

        That is where an accidental 0-based list comes from.
        """
        groups = _result(errors=["first", "second"]).message_groups()

        assert groups[0].numbered() == ((1, "first"), (2, "second"))
        assert groups[0].count() == 2
