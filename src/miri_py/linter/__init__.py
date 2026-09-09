"""MIRI Linter - Comprehensive Python package and WHL validation system.

This module provides comprehensive validation for Python packages and wheels,
covering both standard WHL compliance and MIRI Standard compliance.

The linter uses a 4-layer validation architecture:
1. Standard WHL Validation - Integration with existing industry tools
2. MIRI Compliance Validation - Custom validation for MIRI metadata
3. SDK Quality Assessment - Comprehensive quality metrics
4. Best Practices Validation - Industry best practices enforcement

Example:
    >>> from miri_py.linter import MIRILinter
    >>> linter = MIRILinter()
    >>> result = linter.validate(Path("package.whl"))
    >>> print(f"Overall Score: {result.overall_score}/100")
    >>> print(f"Compliance Level: {result.compliance_level}")
"""

from .main import MIRILinter
from .models.layers import (
    BestPracticesResult,
    MIRIComplianceResult,
    QualityAssessmentResult,
    StandardWHLResult,
)
from .models.report import LinterReport
from .models.results import ComplianceLevel, ValidationResult

__all__ = [
    "MIRILinter",
    "LinterReport",
    "ValidationResult",
    "ComplianceLevel",
    "StandardWHLResult",
    "MIRIComplianceResult",
    "QualityAssessmentResult",
    "BestPracticesResult",
]
