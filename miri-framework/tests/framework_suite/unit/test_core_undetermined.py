"""A report says how many Core MUSTs its Core answer did not look at.

`core_conforming` is true when no Core MUST failed, and the standard calls
a package Core-conforming when it PASSES every one. A run without
execution never judges graceful degradation, so the field was true with
nothing beside it to say a Core MUST had gone unassessed.
"""

from __future__ import annotations

import pytest

from miri_framework.engine import CheckOutcome, CheckRegistry, SkipReason, Violation
from miri_framework.engine.models import CheckDefinition, Level
from miri_framework.engine.policy import get_policy
from miri_framework.reporting.lint_report import LintReport
from miri_framework.reporting.report import build_lint_report


@pytest.fixture(scope="module")
def registry() -> CheckRegistry:
    """The vendored registry, loaded once.

    Returns:
        The registry.
    """
    return CheckRegistry.load()


def _musts(registry: CheckRegistry, *, core: bool) -> list[CheckDefinition]:
    """The unconditional MUST checks inside or outside the Core subset.

    Args:
        registry: The check definitions.
        core: Whether to return the Core ones or the others.

    Returns:
        Their definitions, in registry order.
    """
    policy = get_policy()
    return [
        check
        for check in registry.active()
        if check.level is Level.MUST and policy.is_core(check.id) is core
    ]


def _report(registry: CheckRegistry, *changed: CheckOutcome) -> LintReport:
    """A report where every check passed except the ones given.

    Args:
        registry: The check definitions.
        *changed: The outcomes that replace a pass.

    Returns:
        The report.
    """
    outcomes = {check.id: CheckOutcome.passed(check) for check in registry.active()}
    outcomes.update({outcome.check_id: outcome for outcome in changed})
    return build_lint_report(list(outcomes.values()), registry, "pkg", "1.0.0")


@pytest.mark.unit
class TestTheCoreAnswerSaysWhatItSkipped:
    """The count beside `core_conforming`."""

    def test_an_unassessed_core_must_is_counted(self, registry: CheckRegistry) -> None:
        """Nothing failed, but one Core MUST was never judged.

        Args:
            registry: The check definitions.
        """
        # Arrange
        check = _musts(registry, core=True)[-1]
        skipped = CheckOutcome.skipped(check, SkipReason.EXECUTION_DISABLED)

        # Act
        scores = _report(registry, skipped).as_document()["scores"]

        # Assert
        assert isinstance(scores, dict)
        assert scores["core_conforming"] is True
        assert scores["core_undetermined"] == 1

    def test_an_unassessed_must_outside_core_is_not(
        self, registry: CheckRegistry
    ) -> None:
        """It leaves the full profile undetermined and Core alone.

        Args:
            registry: The check definitions.
        """
        # Arrange
        check = _musts(registry, core=False)[0]
        skipped = CheckOutcome.skipped(check, SkipReason.EXECUTION_DISABLED)

        # Act
        scores = _report(registry, skipped).scores

        # Assert
        assert scores.undetermined == 1
        assert scores.core_undetermined == 0

    def test_a_check_that_does_not_apply_is_not(self, registry: CheckRegistry) -> None:
        """An obligation the wheel does not have leaves nothing unknown.

        Args:
            registry: The check definitions.
        """
        # Arrange
        check = _musts(registry, core=True)[-1]
        excluded = CheckOutcome.skipped(check, SkipReason.CONDITION_NOT_APPLICABLE)

        # Act
        scores = _report(registry, excluded).scores

        # Assert
        assert scores.core_undetermined == 0

    def test_a_failed_core_must_is_a_failure(self, registry: CheckRegistry) -> None:
        """It turns the answer false; it is not also counted as unassessed.

        Args:
            registry: The check definitions.
        """
        # Arrange
        check = _musts(registry, core=True)[0]
        failed = CheckOutcome.failed(check, [Violation.for_check(check, "broken")])

        # Act
        scores = _report(registry, failed).scores

        # Assert
        assert scores.core_conforming is False
        assert scores.core_undetermined == 0
