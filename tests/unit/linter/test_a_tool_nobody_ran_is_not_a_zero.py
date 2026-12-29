"""A tool that reached no verdict is not one that rejected the package.

A tool that timed out or could not be launched was recorded as
`passed=False`, so `analyze-code` reported a score of 0 for it.
"""

from __future__ import annotations

import pytest

from miri_py.features.analyze.engine.integrations import (
    ExternalToolResult,
    ToolOutcome,
    ToolStatus,
)

pytestmark = pytest.mark.unit


def test_a_timeout_is_an_error_not_a_zero() -> None:
    """It was COMPLETED with score 0, `bool(None)` taken as the verdict."""
    outcome = ToolOutcome.of(ExternalToolResult.timed_out(1))

    assert outcome.status is ToolStatus.ERROR
    assert outcome.ran() is False


def test_a_rejection_still_completes_at_zero() -> None:
    """The control: a tool that said no did run."""
    outcome = ToolOutcome.of(ExternalToolResult(passed=False))

    assert outcome.status is ToolStatus.COMPLETED
    assert outcome.score == 0.0
