"""Each `--json` payload builds itself from the result it publishes.

The builders were free functions in the service modules, each reading a
result's fields one at a time. They are now classmethods on the payload,
so the shape of the payload and the reading of the result sit together.
"""

from pathlib import Path

import pytest

from miri_framework.cli.doctor import DiagnosticResult, DoctorPayload
from miri_py.core.validation_models import ValidationResult
from miri_py.features.analyze.service import QualityTool
from miri_py.features.validate.service.check import CheckPayload, CheckSeverity
from miri_py.features.validate.service.validate import (
    ValidationPayload,
    ValidationScope,
)

ERRORS = ["manifest.json is missing", "patterns.json is invalid"]
WARNINGS = ["examples/ is empty"]
SUGGESTIONS = ["add a migration guide"]
PACKAGE = "./my-package"


def failing_result() -> ValidationResult:
    """A result with errors, warnings and suggestions.

    Returns:
        A non-compliant result.
    """
    return ValidationResult(
        is_compliant=False,
        compliance_level="none",
        errors=list(ERRORS),
        warnings=list(WARNINGS),
        suggestions=list(SUGGESTIONS),
    )


@pytest.mark.unit
class TestCheckPayload:
    """`miri check` shows errors, then warnings, and nothing else."""

    def test_it_copies_the_result(self) -> None:
        """The path is kept as given and the messages are copied."""
        payload = CheckPayload.of(Path(PACKAGE), failing_result())
        assert payload.package_path == str(Path(PACKAGE))
        assert not payload.is_compliant
        assert payload.compliance_level == "none"
        assert payload.errors == ERRORS
        assert payload.warnings == WARNINGS

    def test_findings_put_errors_before_warnings(self) -> None:
        """Suggestions are noise in a quick check, so they are left out."""
        payload = CheckPayload(errors=ERRORS, warnings=WARNINGS)
        assert payload.findings() == [
            (CheckSeverity.ERROR, ERRORS[0]),
            (CheckSeverity.ERROR, ERRORS[1]),
            (CheckSeverity.WARNING, WARNINGS[0]),
        ]

    def test_a_clean_check_has_no_findings(self) -> None:
        """Nothing to show is an empty list, not a heading."""
        assert CheckPayload(is_compliant=True).findings() == []


@pytest.mark.unit
class TestValidationPayload:
    """`miri validate --json` counts what it lists."""

    def test_it_copies_the_result_and_counts_it(self) -> None:
        """The summary counts agree with the lists beside them."""
        payload = ValidationPayload.of(failing_result(), ValidationScope.SCHEMAS.label)
        assert payload.scope == ValidationScope.SCHEMAS.label
        assert payload.errors == ERRORS
        assert payload.warnings == WARNINGS
        assert payload.suggestions == SUGGESTIONS
        assert payload.summary.error_count == len(ERRORS)
        assert payload.summary.warning_count == len(WARNINGS)
        assert payload.summary.suggestion_count == len(SUGGESTIONS)


@pytest.mark.unit
class TestDoctorPayload:
    """`miri doctor --json` publishes the run as it stands."""

    def test_a_failed_run_is_unhealthy_and_says_why(self) -> None:
        """Issues and recommendations reach the payload in order."""
        result = DiagnosticResult()
        result.fail(ERRORS[0])
        result.recommend(SUGGESTIONS[0])
        payload = DoctorPayload.of(result)
        assert not payload.is_healthy
        assert payload.issues == [ERRORS[0]]
        assert payload.recommendations == [SUGGESTIONS[0]]
        assert payload.fixes_applied == []

    def test_a_fresh_run_is_healthy(self) -> None:
        """A run that recorded nothing has nothing to report."""
        payload = DoctorPayload.of(DiagnosticResult())
        assert payload.is_healthy
        assert payload.issues == []


@pytest.mark.unit
class TestSelectingTools:
    """`QualityTool.selected` keeps the enum's order, not the caller's."""

    def test_nothing_requested_is_every_tool(self) -> None:
        """The default runs everything."""
        assert QualityTool.selected() == list(QualityTool)

    def test_a_request_is_put_in_declaration_order(self) -> None:
        """The order tools run in does not depend on how they were typed."""
        requested = [QualityTool.PYDISTCHECK, QualityTool.MYPY]
        chosen = QualityTool.selected(requested)
        assert set(chosen) == set(requested)
        assert chosen == [tool for tool in QualityTool if tool in requested]
