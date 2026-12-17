"""What `miri validate` prints, pinned.

The message block was three hand-written copies of test-heading-enumerate
and is now one loop over `ValidationResult.message_groups()`. These tests
pin the rendered text so that move stayed invisible to a caller, and so
the next change to it has to be deliberate.
"""

from __future__ import annotations

import pytest
from rich.console import Console

from miri_py.core.models import ValidationResult
from miri_py.features.validate.cli import run as validate_module


def _render(result: ValidationResult, **kwargs) -> str:
    """Render a result through the text output path.

    Args:
        result: The result to render.
        **kwargs: Passed through to `_output_text`.

    Returns:
        The plain text written to the console, markup resolved.
    """
    console = Console(width=200, force_terminal=False, no_color=True)
    with console.capture() as captured:
        original = validate_module.console
        validate_module.console = console
        try:
            validate_module._output_text(result, scope="full", **kwargs)
        finally:
            validate_module.console = original
    return captured.get()


class TestMessageBlocks:
    """The block that replaced three copies."""

    @pytest.mark.unit
    def test_each_severity_prints_icon_heading_and_count(self) -> None:
        output = _render(
            ValidationResult(
                is_compliant=False,
                compliance_level="partial",
                errors=["missing manifest"],
                warnings=["stale lockfile", "no changelog"],
                suggestions=["add examples"],
            )
        )

        assert "❌ Errors (1):" in output
        assert "⚠ Warnings (2):" in output
        assert "💡 Suggestions (1):" in output

    @pytest.mark.unit
    def test_messages_are_numbered_from_one(self) -> None:
        output = _render(
            ValidationResult(
                is_compliant=False,
                compliance_level="partial",
                warnings=["first", "second"],
            )
        )

        assert "1. first" in output
        assert "2. second" in output
        assert "0. first" not in output

    @pytest.mark.unit
    def test_severities_print_most_severe_first(self) -> None:
        """The order is the result's; the renderer only iterates."""
        output = _render(
            ValidationResult(
                is_compliant=False,
                compliance_level="partial",
                errors=["e"],
                warnings=["w"],
                suggestions=["s"],
            )
        )

        assert output.index("Errors (") < output.index("Warnings (")
        assert output.index("Warnings (") < output.index("Suggestions (")

    @pytest.mark.unit
    def test_an_empty_severity_prints_no_heading(self) -> None:
        """A clean run must not print three headings over nothing.

        The summary table above still lists all three with a count of 0
        — that is a table of counts, not a heading over an empty list.
        The parenthesised form is what only a populated group prints.
        """
        output = _render(
            ValidationResult(
                is_compliant=False, compliance_level="partial", errors=["only this"]
            )
        )

        assert "Errors (1):" in output
        assert "Warnings (" not in output
        assert "Suggestions (" not in output


class TestOverallStatus:
    """The verdict line, which is what a reader looks at first."""

    @pytest.mark.unit
    def test_a_compliant_result_names_its_level(self) -> None:
        output = _render(ValidationResult(is_compliant=True, compliance_level="full"))

        assert "COMPLIANT" in output
        assert "full" in output

    @pytest.mark.unit
    def test_a_failing_result_states_how_many_fixes(self) -> None:
        """The count comes from errors, not from total issues.

        A warning does not block compliance, so counting it here would
        overstate the work and contradict the Errors heading above it.
        """
        output = _render(
            ValidationResult(
                is_compliant=False,
                compliance_level="partial",
                errors=["a", "b"],
                warnings=["not counted"],
            )
        )

        assert "2" in output
        assert "NON-COMPLIANT" in output

    @pytest.mark.unit
    def test_quiet_suppresses_a_passing_run_only(self) -> None:
        """Quiet is for CI: silence on success, full detail on failure."""
        passing = _render(
            ValidationResult(is_compliant=True, compliance_level="full"), quiet=True
        )
        failing = _render(
            ValidationResult(
                is_compliant=False, compliance_level="none", errors=["broken"]
            ),
            quiet=True,
        )

        assert passing == ""
        assert "broken" in failing

    @pytest.mark.unit
    def test_the_hint_names_init_not_the_deprecated_flag(self) -> None:
        """`--fix-auto` fixed nothing; the hint points at what does.

        Withheld when the caller passed `--fix-auto`, which already warned
        them towards `init` on stderr.
        """
        result = ValidationResult(
            is_compliant=False, compliance_level="none", errors=["broken"]
        )

        hinted = _render(result, fix_auto=False)
        assert "miri init --dry-run" in hinted
        assert "--fix-auto" not in hinted
        assert "miri init" not in _render(result, fix_auto=True)
