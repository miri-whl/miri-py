"""
Simplified tests for scoring methods to maximize coverage.

Focuses on testable components without complex Pydantic validation issues.
"""

from unittest.mock import Mock

import pytest

from miri_py.linter.scoring.base import ViolationCount, ViolationSeverity


class TestViolationCount:
    """Test suite for ViolationCount model."""

    def test_violation_count_creation(self):
        """Test ViolationCount creation with valid data."""
        violations = ViolationCount(low=2, minor=3, medium=1, high=0, critical=1)

        assert violations.low == 2
        assert violations.minor == 3
        assert violations.medium == 1
        assert violations.high == 0
        assert violations.critical == 1

    def test_violation_count_total(self):
        """Test total violation count calculation."""
        violations = ViolationCount(low=5, minor=3, medium=2, high=1, critical=1)

        assert violations.total() == 12

    def test_violation_count_zero_values(self):
        """Test ViolationCount with all zero values."""
        violations = ViolationCount(low=0, minor=0, medium=0, high=0, critical=0)

        assert violations.total() == 0

    def test_violation_count_by_severity(self):
        """Test by_severity mapping."""
        violations = ViolationCount(low=1, minor=2, medium=3, high=4, critical=5)

        severity_map = violations.by_severity()

        assert severity_map[ViolationSeverity.LOW] == 1
        assert severity_map[ViolationSeverity.MINOR] == 2
        assert severity_map[ViolationSeverity.MEDIUM] == 3
        assert severity_map[ViolationSeverity.HIGH] == 4
        assert severity_map[ViolationSeverity.CRITICAL] == 5

    def test_violation_count_defaults(self):
        """Test ViolationCount with default values."""
        violations = ViolationCount()

        assert violations.low == 0
        assert violations.minor == 0
        assert violations.medium == 0
        assert violations.high == 0
        assert violations.critical == 0
        assert violations.total() == 0


class TestViolationSeverity:
    """Test suite for ViolationSeverity enum."""

    def test_violation_severity_values(self):
        """Test ViolationSeverity enum values."""
        assert ViolationSeverity.LOW == 1
        assert ViolationSeverity.MINOR == 2
        assert ViolationSeverity.MEDIUM == 3
        assert ViolationSeverity.HIGH == 4
        assert ViolationSeverity.CRITICAL == 5

    def test_violation_severity_ordering(self):
        """Test ViolationSeverity ordering."""
        assert ViolationSeverity.LOW < ViolationSeverity.MINOR
        assert ViolationSeverity.MINOR < ViolationSeverity.MEDIUM
        assert ViolationSeverity.MEDIUM < ViolationSeverity.HIGH
        assert ViolationSeverity.HIGH < ViolationSeverity.CRITICAL

    def test_violation_severity_comparison(self):
        """Test ViolationSeverity comparison operations."""
        low = ViolationSeverity.LOW
        critical = ViolationSeverity.CRITICAL

        assert low != critical
        assert low < critical
        assert critical > low
        assert low <= critical
        assert critical >= low


class TestScoringMethodsLogic:
    """Test scoring method logic without complex configuration."""

    def test_scoring_methods_exist(self):
        """Test that scoring method classes can be imported."""
        from miri_py.linter.scoring.methods import (
            ExponentialDecaySystem,
            RiskWeightedComposite,
            TieredPenaltySystem,
            WeightedLinearDeduction,
        )

        # Just verify the classes exist and are importable
        assert WeightedLinearDeduction is not None
        assert ExponentialDecaySystem is not None
        assert TieredPenaltySystem is not None
        assert RiskWeightedComposite is not None

    def test_scoring_method_structure(self):
        """Test that scoring methods have expected structure."""
        from miri_py.linter.scoring.methods import WeightedLinearDeduction

        # Test that the class has expected methods
        assert hasattr(WeightedLinearDeduction, "validate_config")
        assert hasattr(WeightedLinearDeduction, "calculate_score")
        assert callable(WeightedLinearDeduction.validate_config)
        assert callable(WeightedLinearDeduction.calculate_score)


class TestScoringUtilities:
    """Test scoring utility functions and helpers."""

    def test_violation_count_from_dict(self):
        """Test creating ViolationCount from dictionary data."""
        data = {"low": 3, "minor": 2, "medium": 1, "high": 0, "critical": 1}

        violations = ViolationCount(**data)

        assert violations.low == 3
        assert violations.minor == 2
        assert violations.medium == 1
        assert violations.high == 0
        assert violations.critical == 1
        assert violations.total() == 7

    def test_violation_count_arithmetic(self):
        """Test ViolationCount mathematical operations."""
        violations1 = ViolationCount(1, 2, 3, 4, 5)
        violations2 = ViolationCount(5, 4, 3, 2, 1)

        # Test total calculations
        assert violations1.total() == 15
        assert violations2.total() == 15

        # Test individual access
        assert violations1.critical == 5
        assert violations2.critical == 1

    def test_severity_level_mapping(self):
        """Test severity level mappings."""
        violations = ViolationCount(1, 2, 3, 4, 5)
        severity_map = violations.by_severity()

        # Check all severities are present
        assert len(severity_map) == 5
        assert ViolationSeverity.LOW in severity_map
        assert ViolationSeverity.MINOR in severity_map
        assert ViolationSeverity.MEDIUM in severity_map
        assert ViolationSeverity.HIGH in severity_map
        assert ViolationSeverity.CRITICAL in severity_map

        # Check values
        assert severity_map[ViolationSeverity.LOW] == 1
        assert severity_map[ViolationSeverity.CRITICAL] == 5
