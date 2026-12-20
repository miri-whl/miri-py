"""Typed returns that stopped reporting a number nobody measured.

Two of the positional tuples this round replaced also defaulted a
measurement to 0. With radon missing, a misplaced example's worst
complexity printed as 0. With no rating line in pyroma's output, the
package read as rated 0/10, and `analyze-code` scored a passing run 0%.
Each bug test has a control showing that a real reading still reads.
"""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path
from typing import Final

import pytest

from miri_framework.engine.runner import LinterCapabilities
from miri_py.core.models import LabelledMessages
from miri_py.features.analyze.engine.integrations import PyromaIntegration
from miri_py.features.analyze.engine.integrations.protocol import (
    ToolOutcome,
    ToolStatus,
)
from miri_py.features.score.engine.substance_scan import (
    COMPLEXITY_NOT_MEASURED,
    _misplaced_python_stats,
)

EXAMPLE_MEMBER: Final[str] = "pkg/docs/example.py"
EXAMPLE_SOURCE: Final[str] = (
    "def main():\n"
    "    try:\n"
    "        return 1\n"
    "    except ValueError:\n"
    "        return 2\n"
)
SDIST: Final[Path] = Path("pkg-1.0.tar.gz")
UNRATED_STDOUT: Final[str] = "Checking pkg-1.0.tar.gz\nFound pkg\n"
RATED_STDOUT: Final[str] = UNRATED_STDOUT + "Your package scores 8/10\n"


class _OneFileWheel:
    """The one method `_misplaced_python_stats` reads from a wheel."""

    def read_text(self, member: str) -> str | None:
        """The example's source, for the one member this wheel holds.

        Args:
            member: The archive member asked for.

        Returns:
            The source, or None for any other member.
        """
        return EXAMPLE_SOURCE if member == EXAMPLE_MEMBER else None


def _pyroma_printing(monkeypatch: pytest.MonkeyPatch, stdout: str) -> PyromaIntegration:
    """A pyroma integration whose run prints the given stdout.

    Args:
        monkeypatch: The fixture to patch the subprocess with.
        stdout: What the run prints.

    Returns:
        The integration, reporting pyroma installed.
    """

    def _run(*args: object, **kwargs: object) -> subprocess.CompletedProcess[str]:
        return subprocess.CompletedProcess(
            args=["pyroma"], returncode=0, stdout=stdout, stderr=""
        )

    monkeypatch.setattr(
        "miri_py.features.analyze.engine.integrations.pyroma.subprocess.run", _run
    )
    integration = PyromaIntegration()
    monkeypatch.setattr(integration, "is_available", lambda: True)
    return integration


@pytest.mark.unit
class TestAComplexityRadonNeverMeasured:
    """With radon missing, the report says so instead of printing 0."""

    def test_radon_missing_reports_no_complexity(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """The old tuple carried 0 here."""
        # Arrange
        monkeypatch.setitem(sys.modules, "radon.complexity", None)

        # Act
        stats = _misplaced_python_stats(_OneFileWheel(), [EXAMPLE_MEMBER])  # type: ignore[arg-type]

        # Assert
        assert stats.compiling == 1
        assert stats.with_handling == 1
        assert stats.worst_complexity is None
        assert stats.complexity_label() == COMPLEXITY_NOT_MEASURED

    def test_radon_present_still_reports_the_number(self) -> None:
        """Control: a measured complexity still prints as a number."""
        # Arrange
        members = [EXAMPLE_MEMBER]

        # Act
        stats = _misplaced_python_stats(_OneFileWheel(), members)  # type: ignore[arg-type]

        # Assert
        assert stats.worst_complexity == 2
        assert stats.complexity_label() == "2"


@pytest.mark.unit
class TestARatingPyromaNeverGave:
    """Output with no rating line is unrated, not rated 0/10."""

    def test_no_rating_line_is_no_score(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """The old parser started the rating at 0 and kept it."""
        # Arrange
        integration = _pyroma_printing(monkeypatch, UNRATED_STDOUT)

        # Act
        result = integration.validate(SDIST)

        # Assert
        assert result.passed
        assert result.score is None

    def test_analyze_code_scores_an_unrated_pass_as_a_pass(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """A clean run with no rating was scored 0% from the default."""
        # Arrange
        result = _pyroma_printing(monkeypatch, UNRATED_STDOUT).validate(SDIST)

        # Act
        outcome = ToolOutcome.of(result)

        # Assert
        assert outcome.status is ToolStatus.COMPLETED
        assert outcome.score == 100.0

    def test_a_real_rating_still_scales(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """Control: 8/10 still reads as 80%."""
        # Arrange
        result = _pyroma_printing(monkeypatch, RATED_STDOUT).validate(SDIST)

        # Act
        outcome = ToolOutcome.of(result)

        # Assert
        assert result.score == 8
        assert outcome.score == 80.0


@pytest.mark.unit
class TestTheNamedCopies:
    """The helpers that replaced string-keyed `model_copy` calls."""

    def test_combined_keeps_each_kind_in_order(self) -> None:
        """Errors stay errors and warnings stay warnings, in step order."""
        # Arrange
        parts = [
            LabelledMessages(errors=["e1"], warnings=["w1"]),
            LabelledMessages(warnings=["w2"]),
            LabelledMessages(errors=["e2"]),
        ]

        # Act
        found = LabelledMessages.combined(parts)

        # Assert
        assert found.errors == ["e1", "e2"]
        assert found.warnings == ["w1", "w2"]

    def test_with_previous_release_changes_only_that(self) -> None:
        """The other two capabilities survive the copy."""
        # Arrange
        capabilities = LinterCapabilities(network=True, execution=True)

        # Act
        copied = capabilities.with_previous_release()

        # Assert
        assert copied == LinterCapabilities(
            network=True, previous_release=True, execution=True
        )
