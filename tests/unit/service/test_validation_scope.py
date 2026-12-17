"""What a validation run covers.

A four-way choice carried as three booleans and spelled out three times:
once as a nested conditional building the label, once as an if/elif
choosing which validator method to call, and once more to repeat that
choice when re-validating after fixes. Three copies of one decision,
each free to disagree with the others.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from miri_py.features.validate.engine.validator import MiriValidator
from miri_py.features.validate.service.validate import ValidationScope


class TestScopeChoice:
    """The flags, resolved once."""

    @pytest.mark.parametrize(
        ("flags", "expected"),
        [
            ({"metadata_only": True}, ValidationScope.METADATA),
            ({"schemas_only": True}, ValidationScope.SCHEMAS),
            ({"examples_only": True}, ValidationScope.EXAMPLES),
            ({}, ValidationScope.PROJECT),
        ],
    )
    def test_flags_select_a_scope(
        self, flags: dict[str, bool], expected: ValidationScope
    ) -> None:
        """Each flag picks its scope; none picks the whole project."""
        defaults = {
            "metadata_only": False,
            "schemas_only": False,
            "examples_only": False,
        }

        assert ValidationScope.chosen(**{**defaults, **flags}) is expected

    def test_metadata_wins_when_several_are_set(self) -> None:
        """The precedence the if/elif chain had."""
        assert (
            ValidationScope.chosen(
                metadata_only=True, schemas_only=True, examples_only=True
            )
            is ValidationScope.METADATA
        )

    @pytest.mark.parametrize("scope", list(ValidationScope))
    def test_every_scope_has_a_label(self, scope: ValidationScope) -> None:
        """The label the reader is shown lives on the member."""
        assert scope.label

    def test_the_project_label_is_unchanged(self) -> None:
        """It reads `full project`, not `project`."""
        assert ValidationScope.PROJECT.label == "full project"


class TestScopeRuns:
    """Each scope reaches its own validator method."""

    @pytest.mark.parametrize("scope", list(ValidationScope))
    def test_every_scope_validates(self, scope: ValidationScope) -> None:
        """No scope dispatches to nothing.

        The dispatch is explicit rather than a name looked up with
        getattr, so a renamed method fails at import.
        """
        result = scope.run(MiriValidator(), Path.cwd())

        assert result is not None
        assert hasattr(result, "is_compliant")
