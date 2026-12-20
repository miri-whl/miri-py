"""External tools must actually run, and say honestly when they cannot.

`analyze-code` called `run_analysis(...)` on all four integrations. None
of them has that method — it is `validate` — and one call named a class
that does not exist at all (`PydistcheckIntegration` for
`PyDistCheckIntegration`). Every call sat inside `except Exception` and
returned `{"status": "error"}`, so four external-tool analyses reported
failure instead of running, which a user reads as "the tool is not
installed".

Nothing caught it because the four integrations shared an interface that
had no name. `ExternalTool` names it, and these tests hold both halves:
the real classes satisfy it, and `run_tool` maps what they return.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest

from miri_py.features.analyze.engine.integrations import (
    CheckWheelContentsIntegration,
    ExternalTool,
    PyDistCheckIntegration,
    PyromaIntegration,
    ToolOutcome,
    ToolStatus,
    TwineCheckIntegration,
    run_tool,
)
from miri_py.features.analyze.engine.integrations.protocol import ExternalToolResult

REAL_INTEGRATIONS = [
    CheckWheelContentsIntegration,
    TwineCheckIntegration,
    PyromaIntegration,
    PyDistCheckIntegration,
]


class _FakeTool:
    """A tool that reports whatever the test hands it."""

    def __init__(self, *, available: bool = True, result: Any = None) -> None:
        """Set up the double.

        Args:
            available: What `is_available` should answer.
            result: What `validate` should return, or an exception to raise.
        """
        self._available = available
        self._result = result

    def is_available(self) -> bool:
        """Whether this tool claims to be installed.

        Returns:
            The configured answer.
        """
        return self._available

    def validate(self, wheel_path: Path) -> ExternalToolResult:
        """Return the configured result, or raise it.

        Args:
            wheel_path: Ignored.

        Returns:
            The configured result.

        Raises:
            Exception: When the test configured one.
        """
        if isinstance(self._result, Exception):
            raise self._result
        return ExternalToolResult.model_validate(self._result or {})

    def install_instructions(self) -> str:
        """How to install this tool.

        Returns:
            A fixed instruction.
        """
        return "pip install faketool"


@pytest.mark.unit
@pytest.mark.parametrize("integration", REAL_INTEGRATIONS, ids=lambda c: c.__name__)
def test_every_shipped_integration_satisfies_the_protocol(integration: type) -> None:
    """The interface all four already had, now checkable."""
    assert isinstance(integration(), ExternalTool)


@pytest.mark.unit
@pytest.mark.parametrize("integration", REAL_INTEGRATIONS, ids=lambda c: c.__name__)
def test_no_integration_offers_the_method_the_caller_used(integration: type) -> None:
    """`run_analysis` never existed; the regression is calling it again."""
    assert not hasattr(integration(), "run_analysis"), (
        "if this method now exists, check that analyze-code still calls "
        "validate() through run_tool rather than reverting"
    )


@pytest.mark.unit
def test_a_missing_tool_is_unavailable_not_an_error() -> None:
    """Two different answers, and collapsing them hid the bug.

    "The tool is broken" and "the tool is not installed" look the same
    to a user once both are reported as an error — which is exactly why
    four calls to a nonexistent method went unnoticed.
    """
    outcome = run_tool(_FakeTool(available=False), Path("x.whl"))

    assert outcome.status is ToolStatus.UNAVAILABLE
    assert outcome.error == "pip install faketool"
    assert not outcome.ran()


@pytest.mark.unit
def test_a_passing_tool_completes_with_a_full_score() -> None:
    """A pass-or-fail tool scores in percent, like every other score."""
    outcome = run_tool(_FakeTool(result={"passed": True, "issues": []}), Path("x.whl"))

    assert outcome.status is ToolStatus.COMPLETED
    assert outcome.score == 100.0
    assert outcome.ran()


@pytest.mark.unit
def test_a_failing_tool_completes_and_carries_its_issues() -> None:
    """Failing is still a verdict; the issues must survive."""
    outcome = run_tool(
        _FakeTool(result={"passed": False, "issues": ["bad record", "stray file"]}),
        Path("x.whl"),
    )

    assert outcome.status is ToolStatus.COMPLETED
    assert outcome.score == 0.0
    assert outcome.issues == ["bad record", "stray file"]


@pytest.mark.unit
def test_pyromas_rating_out_of_ten_is_scaled_to_percent() -> None:
    """Everything downstream grades in percent.

    `grade_for` awards an A at 90. Passing pyroma's raw 10 through
    would have graded a perfect package an F.
    """
    outcome = run_tool(_FakeTool(result={"passed": True, "score": 9}), Path("x.whl"))

    assert outcome.score == 90.0


@pytest.mark.unit
def test_a_tool_that_raises_is_an_error_with_the_reason() -> None:
    """A subprocess boundary can throw; the reason must reach the report."""
    outcome = run_tool(_FakeTool(result=OSError("no such binary")), Path("x.whl"))

    assert outcome.status is ToolStatus.ERROR
    assert "no such binary" in outcome.error


@pytest.mark.unit
def test_a_tool_reporting_itself_unavailable_is_believed() -> None:
    """pyroma answers `available: False` for wheels rather than failing."""
    outcome = run_tool(
        _FakeTool(result={"available": False, "error": "wheels unsupported"}),
        Path("x.whl"),
    )

    assert outcome.status is ToolStatus.UNAVAILABLE
    assert outcome.error == "wheels unsupported"


@pytest.mark.unit
def test_a_tool_that_did_not_run_contributes_no_score() -> None:
    """The summary averages the scores it finds.

    An unavailable tool scoring zero would drag the average down and
    grade a package on tools nobody installed.
    """
    for outcome in (
        ToolOutcome.unavailable(_FakeTool(available=False)),
        ToolOutcome.failed(OSError("boom")),
    ):
        assert "score" not in outcome.to_wire()


@pytest.mark.unit
def test_the_wire_entry_always_names_a_status() -> None:
    """`AnalysisSummary.of` counts completions by this key."""
    for outcome in (
        ToolOutcome.unavailable(_FakeTool(available=False)),
        ToolOutcome.failed(OSError("boom")),
        ToolOutcome.of(ExternalToolResult(passed=True)),
    ):
        assert outcome.to_wire()["status"] in {s.value for s in ToolStatus}


@pytest.mark.unit
def test_the_status_vocabulary_matches_what_the_command_publishes() -> None:
    """One spelling per concept, and it is the published one.

    `analyze-code` emits `not_available` at five call sites and that
    string is in output people parse. An enum that named the same state
    `unavailable` would be a second vocabulary for one idea — exactly
    the divergence this enum exists to prevent.
    """
    assert ToolStatus.UNAVAILABLE == "not_available"
    assert {s.value for s in ToolStatus} == {
        "completed",
        "not_available",
        "timeout",
        "error",
    }
