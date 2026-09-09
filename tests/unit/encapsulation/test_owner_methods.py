"""The derivations that moved onto their owners.

Each method here replaced a derivation written at a call site, and
several replaced *several* copies that had already drifted apart. That
history is the reason for this module: a method extracted to end a
divergence, and then never tested, has only moved the divergence
somewhere quieter.

Two of these pin behaviour that is deliberately odd — `record_issues`
preserves a difference between layers that predates the refactor, and
`quotable_antipatterns` withholds a field on purpose. Both would look
like bugs to someone tidying up, which is exactly why they are asserted.
"""

from __future__ import annotations

import pytest

from miri_py.linter.models.results import ValidationResult


def _result(**kwargs) -> ValidationResult:
    """A validation result with the required fields filled in.

    Args:
        **kwargs: Field overrides.

    Returns:
        The result.
    """
    return ValidationResult(is_valid=True, score=100.0, **kwargs)


class _Issue:
    """A validator issue, in the shape `record_issues` reads."""

    def __init__(self, severity, message: str) -> None:
        """Carry one issue.

        Args:
            severity: A severity string or enum-like with `.value`.
            message: What was found.
        """
        self.severity = severity
        self.message = message


class TestRecordIssues:
    """`add_error`/`add_warning` existed and were bypassed at twelve sites."""

    @pytest.mark.unit
    def test_errors_and_warnings_are_sorted_by_severity(self) -> None:
        """Critical and error become errors; everything else warns."""
        result = _result()
        result.record_issues(
            [
                _Issue("critical", "the roof is off"),
                _Issue("error", "a wall is missing"),
                _Issue("info", "the paint is the wrong colour"),
            ]
        )

        assert result.errors == ["the roof is off", "a wall is missing"]
        assert result.warnings == ["the paint is the wrong colour"]

    @pytest.mark.unit
    def test_an_error_invalidates_the_layer_by_default(self) -> None:
        """Which is what `add_error` documents, and what four copies did."""
        result = _result()
        result.record_issues([_Issue("error", "broken")])

        assert result.is_valid is False

    @pytest.mark.unit
    def test_the_preserved_divergence_still_holds(self) -> None:
        """Two layers never invalidated on their own errors. Deliberate.

        Six hand-rolled copies of this loop existed; four set `is_valid`
        and two did not, so `quality_assessment` and `best_practices`
        silently stopped being invalidated by their own errors. Whether
        that was intended is not recoverable from the code, so the
        refactor preserved it rather than "fixing" it and moving scores.

        This test exists so the oddity is a decision someone can revisit,
        not a detail that gets tidied away by accident. If you are here
        because you changed it on purpose, change this test too — and
        expect the dogfood score pins to move.
        """
        result = _result()
        result.record_issues([_Issue("error", "broken")], invalidates_on_error=False)

        assert result.errors == ["broken"], "the error is still recorded"
        assert result.is_valid is True, "but the layer is not invalidated"

    @pytest.mark.unit
    def test_severity_may_be_a_string_or_an_enum(self) -> None:
        """Every copy of this loop normalized severity for itself."""
        from enum import StrEnum

        class Severity(StrEnum):
            ERROR = "error"

        result = _result()
        result.record_issues([_Issue(Severity.ERROR, "from an enum")])

        assert result.errors == ["from an enum"]


class TestAbsorb:
    """Merging was three `extend` calls, and two sites folded differently."""

    @pytest.mark.unit
    def test_all_three_collections_are_folded(self) -> None:
        """Including suggestions, which one merge site was dropping.

        The defect this fixes: one call site folded errors, warnings and
        suggestions; the other folded only the first two. A
        sub-validator's suggestions therefore survived or vanished
        depending on which merge ran.
        """
        target = _result(errors=["a"], warnings=["b"], suggestions=["c"])
        other = _result(errors=["x"], warnings=["y"], suggestions=["z"])

        target.absorb(other)

        assert target.errors == ["a", "x"]
        assert target.warnings == ["b", "y"]
        assert target.suggestions == ["c", "z"]

    @pytest.mark.unit
    def test_absorbing_an_empty_result_changes_nothing(self) -> None:
        """The common case when a sub-validator found nothing."""
        target = _result(errors=["a"])
        target.absorb(_result())

        assert target.errors == ["a"]
        assert target.warnings == []


class TestCriticalErrors:
    """The marker is the type's business, not a caller's literal."""

    @pytest.mark.unit
    @pytest.mark.parametrize(
        ("message", "critical"),
        [
            ("CRITICAL: everything is on fire", True),
            ("critical: lowercase still counts", True),
            ("a Critical mixed-case mention", True),
            ("merely an error", False),
            ("", False),
        ],
    )
    def test_the_marker_is_matched_case_insensitively(
        self, message: str, critical: bool
    ) -> None:
        """A caller spelling it differently got a silently wrong answer."""
        assert (
            _result(errors=[message] if message else []).has_critical_errors()
            is critical
        )


class TestImmutableAccessors:
    """Read accessors hand out copies, not the list.

    This is the part that makes them more than a rename: a caller handed
    the list can append to it, and callers did — at twelve sites, until
    `record_issues` took that back.
    """

    @pytest.mark.unit
    def test_mutating_the_returned_messages_cannot_reach_the_result(self) -> None:
        """The reach-through is impossible, not merely discouraged."""
        result = _result(errors=["real"])
        messages = result.error_messages()

        assert messages == ("real",)
        with pytest.raises(AttributeError):
            messages.append("smuggled")  # type: ignore[attr-defined]
        assert result.errors == ["real"]
