"""A validation result cannot claim compliance while listing errors."""

import pytest

from miri_py.core.models import ValidationResult


@pytest.mark.unit
class TestComplianceConsistency:
    """The guarantee that was written with its decorator commented out."""

    def test_a_compliant_result_may_not_carry_errors(self):
        """`validate_compliance_consistency` stood under a commented-out
        `# @validator("is_compliant")`, so pydantic never called it and
        it was a plain method nothing invoked."""
        with pytest.raises(ValueError, match="Cannot be compliant"):
            ValidationResult(
                is_compliant=True, compliance_level="full", errors=["broken"]
            )

    def test_a_compliant_result_may_carry_warnings(self):
        """Warnings are not errors; nothing forbids this."""
        result = ValidationResult(
            is_compliant=True, compliance_level="full", warnings=["odd"]
        )
        assert result.has_issues

    def test_a_failing_result_may_carry_errors(self):
        """The ordinary case."""
        result = ValidationResult(
            is_compliant=False, compliance_level="partial", errors=["broken"]
        )
        assert result.total_issues == 1


@pytest.mark.unit
class TestCounts:
    """One call where six `len(...)` expressions stood."""

    def test_counts_report_each_kind(self):
        """Three counts, from the result rather than from its lists."""
        counts = ValidationResult(
            is_compliant=False,
            compliance_level="partial",
            errors=["a", "b"],
            warnings=["c"],
            suggestions=["d", "e", "f"],
        ).counts()

        assert (counts.errors, counts.warnings, counts.suggestions) == (2, 1, 3)

    def test_an_empty_result_counts_zero(self):
        """The green-zero branch in the summary table."""
        counts = ValidationResult(is_compliant=True, compliance_level="full").counts()
        assert (counts.errors, counts.warnings, counts.suggestions) == (0, 0, 0)
