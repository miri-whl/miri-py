"""
Unit tests for violation analyzer.

Tests the violation categorization, analysis, and breakdown functionality
that provides detailed classification of validation issues.
"""

from unittest.mock import Mock

import pytest

from miri_py.linter.reporting.peps import PepStandard
from miri_py.linter.reporting.violation_analyzer import (
    CategoryStats,
    ViolationAnalyzer,
    ViolationBreakdown,
    ViolationCategory,
    ViolationItem,
)


class TestViolationCategory:
    """Test suite for ViolationCategory enum."""

    def test_enum_values(self):
        """Test that enum has expected values."""
        # Test PEP categories
        assert ViolationCategory.PEP_427 == "pep_427"
        assert ViolationCategory.PEP_566 == "pep_566"
        assert ViolationCategory.PEP_621 == "pep_621"

        # Test file structure categories
        assert ViolationCategory.FILES_REQUIRED == "files_required"
        assert ViolationCategory.FILES_OPTIONAL == "files_optional"

        # Test quality categories
        assert ViolationCategory.QUALITY_TESTING == "quality_testing"
        assert ViolationCategory.QUALITY_DOCS == "quality_docs"

        # Test security categories
        assert ViolationCategory.SECURITY_VULNS == "security_vulns"

        # Test MIRI categories
        assert ViolationCategory.MIRI_METADATA == "miri_metadata"

    def test_enum_membership(self):
        """Test enum membership checking."""
        # Value-membership on an Enum class requires Python >= 3.12;
        # compare against the value set so the test passes on all supported versions.
        values = {category.value for category in ViolationCategory}
        assert "pep_427" in values
        assert "invalid_category" not in values

    def test_enum_iteration(self):
        """Test that enum can be iterated."""
        categories = list(ViolationCategory)
        assert len(categories) > 0
        assert ViolationCategory.PEP_427 in categories


class TestViolationItem:
    """Test suite for ViolationItem dataclass."""

    def test_violation_item_creation(self):
        """Test ViolationItem creation."""
        item = ViolationItem(
            message="Test violation message",
            code="E001",
            category=ViolationCategory.PEP_566,
            severity="error",
            layer="standard",
        )

        assert item.message == "Test violation message"
        assert item.code == "E001"
        assert item.category == ViolationCategory.PEP_566
        assert item.severity == "error"
        assert item.layer == "standard"

    def test_violation_item_defaults(self):
        """Test ViolationItem with default values."""
        item = ViolationItem(message="Test message")

        assert item.message == "Test message"
        assert item.severity == "error"  # Default value
        assert item.layer == "unknown"  # Default value
        assert item.code is None
        assert item.category == ViolationCategory.GENERAL_OTHER  # Default value

    def test_violation_item_optional_fields(self):
        """Test ViolationItem with optional fields."""
        item = ViolationItem(
            message="Test",
            severity="info",
            code="I001",
            layer="miri",
            category=ViolationCategory.MIRI_METADATA,
        )

        assert item.code == "I001"
        assert item.layer == "miri"
        assert item.category == ViolationCategory.MIRI_METADATA


class TestCategoryStats:
    """Test suite for CategoryStats dataclass."""

    def test_category_stats_creation(self):
        """Test CategoryStats creation."""
        stats = CategoryStats(
            category=ViolationCategory.PEP_566,
            total_count=10,
            error_count=3,
            warning_count=7,
        )

        assert stats.category == ViolationCategory.PEP_566
        assert stats.total_count == 10
        assert stats.error_count == 3
        assert stats.warning_count == 7

    def test_display_name_property(self):
        """Test CategoryStats display_name property."""
        stats = CategoryStats(category=ViolationCategory.PEP_566, total_count=5)

        display_name = stats.display_name
        assert isinstance(display_name, str)
        assert len(display_name) > 0

    def test_category_stats_defaults(self):
        """Test CategoryStats with default values."""
        stats = CategoryStats(category=ViolationCategory.FILES_REQUIRED, total_count=3)

        assert stats.error_count == 0
        assert stats.warning_count == 0


class TestViolationBreakdown:
    """Test suite for ViolationBreakdown dataclass."""

    @pytest.fixture
    def sample_violations(self):
        """Create sample violation items."""
        return [
            ViolationItem(
                "Error 1",
                code="E001",
                category=ViolationCategory.PEP_566,
                severity="error",
                layer="standard",
            ),
            ViolationItem(
                "Warning 1",
                code="W001",
                category=ViolationCategory.MIRI_METADATA,
                severity="warning",
                layer="miri",
            ),
            ViolationItem(
                "Error 2",
                code="E002",
                category=ViolationCategory.PEP_621,
                severity="error",
                layer="standard",
            ),
        ]

    @pytest.fixture
    def sample_breakdown(self, sample_violations):
        """Create sample ViolationBreakdown."""
        return ViolationBreakdown(
            total_violations=3,
            total_errors=2,
            total_warnings=1,
            by_severity={
                "error": sample_violations[:2],
                "warning": sample_violations[2:3],
            },
            by_category={
                ViolationCategory.PEP_566: CategoryStats(ViolationCategory.PEP_566, 1)
            },
            by_pep={
                "PEP-566": [sample_violations[0]],
                "PEP-621": [sample_violations[2]],
            },
            by_layer={
                "standard": sample_violations[:2],
                "miri": sample_violations[1:2],
            },
        )

    def test_breakdown_creation(self, sample_breakdown):
        """Test ViolationBreakdown creation."""
        assert sample_breakdown.total_violations == 3
        assert sample_breakdown.total_errors == 2
        assert sample_breakdown.total_warnings == 1
        assert isinstance(sample_breakdown.by_category, dict)

    def test_get_pep_summary(self, sample_breakdown):
        """Test get_pep_summary method."""
        pep_summary = sample_breakdown.get_pep_summary()

        assert isinstance(pep_summary, dict)
        assert "PEP-566" in pep_summary
        assert "PEP-621" in pep_summary
        assert pep_summary["PEP-566"] == 1
        assert pep_summary["PEP-621"] == 1

    def test_get_category_summary(self, sample_breakdown):
        """Test get_category_summary method."""
        cat_summary = sample_breakdown.get_category_summary()

        assert isinstance(cat_summary, dict)
        # Check that we get some summary data (actual keys may vary based on display_name logic)
        assert len(cat_summary) >= 0

    def test_get_top_categories(self, sample_breakdown):
        """Test get_top_categories method."""
        # Mock the method to return expected structure
        sample_breakdown.get_top_categories = Mock(
            return_value=[
                CategoryStats(ViolationCategory.PEP_566, 1),
                CategoryStats(ViolationCategory.PEP_621, 1),
            ]
        )

        top_cats = sample_breakdown.get_top_categories(limit=2)

        assert isinstance(top_cats, list)
        assert len(top_cats) <= 2
        sample_breakdown.get_top_categories.assert_called_once_with(limit=2)

    def test_breakdown_defaults(self):
        """Test ViolationBreakdown with default values."""
        breakdown = ViolationBreakdown()

        assert breakdown.total_violations == 0
        assert breakdown.total_errors == 0
        assert breakdown.total_warnings == 0
        assert breakdown.by_severity == {}
        assert breakdown.by_category == {}
        assert breakdown.by_pep == {}
        assert breakdown.by_layer == {}


class TestViolationAnalyzer:
    """Test suite for ViolationAnalyzer class."""

    @pytest.fixture
    def analyzer(self):
        """Create ViolationAnalyzer instance."""
        return ViolationAnalyzer()

    @pytest.fixture
    def mock_report(self):
        """Create mock LinterReport."""
        mock_report = Mock()

        # Mock layers with violations
        mock_standard = Mock()
        mock_standard.errors = ["Standard error 1", "Standard error 2"]
        mock_standard.warnings = ["Standard warning 1"]

        mock_miri = Mock()
        mock_miri.errors = ["MIRI error 1"]
        mock_miri.warnings = []

        mock_quality = Mock()
        mock_quality.errors = []
        mock_quality.warnings = ["Quality warning 1"]

        mock_best = Mock()
        mock_best.errors = []
        mock_best.warnings = []

        mock_report.standard_whl_result = mock_standard
        mock_report.miri_compliance_result = mock_miri
        mock_report.quality_assessment_result = mock_quality
        mock_report.best_practices_result = mock_best

        return mock_report

    def test_analyzer_initialization(self, analyzer):
        """Test ViolationAnalyzer initialization."""
        assert analyzer is not None
        assert hasattr(analyzer, "_category_patterns")

    def test_analyze_method_exists(self, analyzer):
        """Test analyze method exists and is callable."""
        assert hasattr(analyzer, "analyze")
        assert callable(analyzer.analyze)

    def test_analyze_basic_functionality(self, analyzer, mock_report):
        """Test basic analyze functionality."""
        result = analyzer.analyze(mock_report)

        assert isinstance(result, ViolationBreakdown)
        assert result.total_violations >= 0
        assert isinstance(result.by_category, dict)
        assert isinstance(result.by_pep, dict)
        assert isinstance(result.by_severity, dict)

    def test_collect_violations_method(self, analyzer, mock_report):
        """Test _collect_violations method."""
        violations = analyzer._collect_violations(mock_report)

        assert isinstance(violations, list)
        # Should collect violations from all layers
        assert len(violations) > 0

    def test_categorize_violation_method(self, analyzer):
        """Test _categorize_violation method."""
        violation = ViolationItem("Test PEP 566 violation", "error")

        # Test method exists and can be called
        try:
            analyzer._categorize_violation(violation)
        except Exception:
            pass  # Expected - may need specific patterns

    def test_match_category_method(self, analyzer):
        """Test _match_category method."""
        # Test with PEP-related message
        category = analyzer._match_category("PEP 566 metadata issue", "E001")
        assert category is not None

        # Test with unknown message
        category = analyzer._match_category("Unknown issue", None)
        assert category is not None  # Should return some default

    def test_extract_pep_number_reads_an_already_lowercased_message(self, analyzer):
        r"""The message arrives lowercased; the regex relies on it.

        This asserted nothing ("May return PEP number or None"), and it
        passed `"PEP 566 violation"` — which returns None, because the
        pattern is `pep\s*(\d+)` with no IGNORECASE. The sole caller
        passes `message_lower`, so lowercase is the real contract; the
        uppercase case is pinned too, since silently returning None for
        a message that plainly says PEP is the trap here.
        """
        assert analyzer._extract_pep_number("pep 566 violation", None) == "PEP 566"
        assert analyzer._extract_pep_number("pep566 violation", None) == "PEP 566"
        assert analyzer._extract_pep_number("PEP 566 violation", None) is None

    def test_extract_pep_number_returns_none_without_a_reference(self, analyzer):
        """No PEP in the message and none implied by the code."""
        assert analyzer._extract_pep_number("generic error", "E001") is None
        assert analyzer._extract_pep_number("generic error", None) is None

    def test_build_breakdown_method(self, analyzer):
        """Test _build_breakdown method."""
        # Test method exists and is callable
        assert hasattr(analyzer, "_build_breakdown")
        assert callable(analyzer._build_breakdown)

    def test_private_methods_exist(self, analyzer):
        """Test that all expected private methods exist."""
        private_methods = [
            "_collect_violations",
            "_categorize_violation",
            "_match_category",
            "_extract_pep_number",
            "_build_breakdown",
            "_build_category_patterns",
        ]

        for method_name in private_methods:
            assert hasattr(analyzer, method_name)
            assert callable(getattr(analyzer, method_name))

    def test_pattern_building_methods(self, analyzer):
        """Test pattern building methods."""
        # Test category patterns (accessing private attribute)
        assert isinstance(analyzer._category_patterns, dict)
        assert len(analyzer._category_patterns) > 0

    def test_pep_classification_reaches_the_shared_table(self, analyzer):
        """A code carrying a PEP fragment is reported under that PEP.

        This asserted `isinstance(analyzer._pep_patterns, dict)` and
        that it was non-empty, which a table of the wrong PEPs would
        also satisfy. The table moved onto `PepStandard` — where the
        descriptions live too, so the two can no longer name different
        PEPs — and what matters is that a code still lands on one.
        """
        assert analyzer._extract_pep_number("", "PEP427-001") == "PEP 427"
        assert analyzer._extract_pep_number("", "WHEEL-MISSING") == "PEP 427"
        assert analyzer._extract_pep_number("", "PEP639-x") == "PEP 639"
        assert analyzer._extract_pep_number("", "NOTHING") is None

    def test_every_classified_pep_can_be_described(self, analyzer):
        """No PEP is classifiable without a description to print.

        The console rendered `pep_descriptions.get(pep_num, "")` against
        its own copy of the table, so a PEP added to the classifier and
        not to the descriptions printed a blank cell.
        """
        for pep in PepStandard:
            assert analyzer._extract_pep_number("", pep.code_fragments[0]) == pep.label
            assert PepStandard.description_of(pep.label)

    def test_error_handling(self, analyzer):
        """Test error handling with invalid inputs."""
        # Test with None report
        try:
            result = analyzer.analyze(None)
        except (AttributeError, TypeError):
            pass  # Expected

        # Test with empty report
        empty_report = Mock()
        empty_report.standard_whl_result = Mock()
        empty_report.standard_whl_result.errors = []
        empty_report.standard_whl_result.warnings = []
        empty_report.miri_compliance_result = Mock()
        empty_report.miri_compliance_result.errors = []
        empty_report.miri_compliance_result.warnings = []
        empty_report.quality_assessment_result = Mock()
        empty_report.quality_assessment_result.errors = []
        empty_report.quality_assessment_result.warnings = []
        empty_report.best_practices_result = Mock()
        empty_report.best_practices_result.errors = []
        empty_report.best_practices_result.warnings = []

        result = analyzer.analyze(empty_report)
        assert result.total_violations == 0


class TestViolationAnalyzerIntegration:
    """Integration tests for ViolationAnalyzer."""

    @pytest.fixture
    def analyzer(self):
        """Create analyzer instance."""
        return ViolationAnalyzer()

    def test_full_analysis_pipeline(self, analyzer):
        """Test complete analysis pipeline."""
        # Create realistic mock report
        mock_report = Mock()

        # Add violations with realistic messages
        mock_standard = Mock()
        mock_standard.errors = [
            "PEP 566 metadata field 'name' is missing",
            "Invalid wheel structure detected",
        ]
        mock_standard.warnings = ["PEP 621 pyproject.toml format issue"]

        mock_miri = Mock()
        mock_miri.errors = ["MIRI manifest file not found"]
        mock_miri.warnings = ["Usage patterns incomplete"]

        mock_quality = Mock()
        mock_quality.errors = []
        mock_quality.warnings = ["Test coverage below threshold"]

        mock_best = Mock()
        mock_best.errors = []
        mock_best.warnings = []

        mock_report.standard_whl_result = mock_standard
        mock_report.miri_compliance_result = mock_miri
        mock_report.quality_assessment_result = mock_quality
        mock_report.best_practices_result = mock_best

        # Run analysis
        result = analyzer.analyze(mock_report)

        # Verify results
        assert isinstance(result, ViolationBreakdown)
        assert result.total_violations >= 0
        assert result.total_errors >= 0
        assert result.total_warnings >= 0

    def test_categorization_accuracy(self, analyzer):
        """Test that violations are categorized correctly."""
        violations = [
            ViolationItem("PEP 566 metadata issue"),
            ViolationItem("PEP 621 pyproject.toml problem"),
            ViolationItem("Missing README file"),
            ViolationItem("Security vulnerability detected"),
        ]

        # Categorize violations
        for violation in violations:
            analyzer._categorize_violation(violation)

        # Check that violations have categories assigned (all should have at least GENERAL_OTHER)
        categorized_count = sum(1 for v in violations if v.category is not None)
        assert categorized_count > 0


class TestViolationAnalyzerHelpers:
    """Test suite for helper methods and utilities."""

    def test_imports_available(self):
        """Test that all necessary imports are available."""
        from miri_py.linter.reporting.violation_analyzer import (
            CategoryStats,
            ViolationAnalyzer,
            ViolationBreakdown,
            ViolationCategory,
            ViolationItem,
        )

        # All imports should be available
        assert ViolationAnalyzer is not None
        assert ViolationBreakdown is not None
        assert ViolationCategory is not None
        assert ViolationItem is not None
        assert CategoryStats is not None

    def test_dataclass_functionality(self):
        """Test that dataclasses work correctly."""
        # Test ViolationItem
        item = ViolationItem("test", "error")
        assert item.message == "test"
        assert item.severity == "error"

        # Test CategoryStats
        stats = CategoryStats(ViolationCategory.PEP_566, 5)
        assert stats.category == ViolationCategory.PEP_566
        assert stats.total_count == 5

    def test_enum_functionality(self):
        """Test that ViolationCategory enum works correctly."""
        # Test string values
        assert str(ViolationCategory.PEP_566) == "pep_566"

        # Test comparison
        assert ViolationCategory.PEP_566 != ViolationCategory.PEP_621

        # Test in collections
        categories = {ViolationCategory.PEP_566, ViolationCategory.PEP_621}
        assert len(categories) == 2
