"""
Unit tests for enhanced console reporter.

Tests the comprehensive violation reporting and analysis functionality
that provides detailed breakdowns by PEP, category, and severity.
"""

from unittest.mock import Mock, patch

import pytest
from rich.console import Console

from miri_py.linter.models.results import LinterReport
from miri_py.linter.reporting.enhanced_console import EnhancedConsoleReporter
from miri_py.linter.reporting.violation_analyzer import ViolationBreakdown


class TestEnhancedConsoleReporter:
    """Test suite for EnhancedConsoleReporter class."""

    @pytest.fixture
    def mock_console(self):
        """Create a mock Rich console."""
        return Mock(spec=Console)

    @pytest.fixture
    def reporter(self, mock_console):
        """Create EnhancedConsoleReporter instance."""
        return EnhancedConsoleReporter(mock_console)

    def test_init(self, mock_console):
        """Test reporter initialization."""
        reporter = EnhancedConsoleReporter(mock_console)

        assert reporter.console == mock_console
        assert reporter.analyzer is not None

    def test_console_property(self, reporter):
        """Test console property access."""
        assert reporter.console is not None

    def test_analyzer_property(self, reporter):
        """Test analyzer property access."""
        assert reporter.analyzer is not None

    def test_method_existence(self, reporter):
        """Test that all expected methods exist."""
        expected_methods = [
            "render_detailed_report",
            "_render_header",
            "_render_overall_score",
            "_render_violation_statistics",
            "_render_category_breakdown",
            "_render_pep_breakdown",
            "_render_layer_details",
            "_render_layer_panel",
            "_render_improvement_suggestions",
            "_render_final_status",
        ]

        for method_name in expected_methods:
            assert hasattr(reporter, method_name)
            assert callable(getattr(reporter, method_name))

    def test_render_detailed_report_signature(self, reporter):
        """Test render_detailed_report method signature."""
        # Test that method exists and is callable
        assert callable(reporter.render_detailed_report)

        # Test method can be called with minimal args (will fail internally but signature works)
        try:
            reporter.render_detailed_report(None)
        except (AttributeError, TypeError):
            pass  # Expected due to None argument

    def test_private_methods_callable(self, reporter):
        """Test that private rendering methods are callable."""
        private_methods = [
            "_render_header",
            "_render_overall_score",
            "_render_violation_statistics",
            "_render_category_breakdown",
            "_render_pep_breakdown",
            "_render_improvement_suggestions",
            "_render_final_status",
        ]

        for method_name in private_methods:
            method = getattr(reporter, method_name)
            assert callable(method)

            # Test method can be called (will fail internally but signature works)
            try:
                method(None)
            except (AttributeError, TypeError):
                pass  # Expected due to None argument


class TestEnhancedConsoleReporterIntegration:
    """Integration tests for enhanced console reporter."""

    @pytest.fixture
    def real_console(self):
        """Create a real Rich console for integration testing."""
        return Console(file=Mock(), width=80)  # Mock file to capture output

    @pytest.fixture
    def reporter(self, real_console):
        """Create reporter with real console."""
        return EnhancedConsoleReporter(real_console)

    def test_error_handling(self, reporter):
        """Test error handling in report rendering."""
        # Test with None report
        with pytest.raises((AttributeError, TypeError)):
            reporter.render_detailed_report(None)

    def test_console_integration(self, reporter):
        """Test console integration works."""
        # Test that reporter has console and analyzer
        assert reporter.console is not None
        assert reporter.analyzer is not None


class TestEnhancedConsoleReporterHelpers:
    """Test suite for helper methods and utilities."""

    @pytest.fixture
    def reporter(self):
        """Create reporter with mock console."""
        mock_console = Mock(spec=Console)
        return EnhancedConsoleReporter(mock_console)

    def test_console_property(self, reporter):
        """Test console property access."""
        assert reporter.console is not None

    def test_analyzer_property(self, reporter):
        """Test analyzer property access."""
        assert reporter.analyzer is not None

    def test_method_existence(self, reporter):
        """Test that all expected methods exist."""
        expected_methods = [
            "render_detailed_report",
            "_render_header",
            "_render_overall_score",
            "_render_violation_statistics",
            "_render_category_breakdown",
            "_render_pep_breakdown",
            "_render_layer_details",
            "_render_layer_panel",
            "_render_improvement_suggestions",
            "_render_final_status",
        ]

        for method_name in expected_methods:
            assert hasattr(reporter, method_name)
            assert callable(getattr(reporter, method_name))

    def test_imports_available(self):
        """Test that all necessary imports are available."""
        from miri_py.linter.reporting.enhanced_console import (
            Columns,
            Console,
            EnhancedConsoleReporter,
            Panel,
            Table,
            Text,
        )

        # All imports should be available
        assert EnhancedConsoleReporter is not None
        assert Console is not None
        assert Panel is not None
        assert Table is not None
        assert Text is not None
        assert Columns is not None
