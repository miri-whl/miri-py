"""Validation layer and rule constants for the MIRI linter."""

from typing import Final

# Validation Layers
VALIDATION_LAYER_EXTERNAL_TOOLS: Final[str] = "external_tools"
VALIDATION_LAYER_STANDARD: Final[str] = "standard_whl"
VALIDATION_LAYER_MIRI: Final[str] = "miri_compliance"
VALIDATION_LAYER_QUALITY: Final[str] = "quality_assessment"
VALIDATION_LAYER_BEST_PRACTICES: Final[str] = "best_practices"

# Validation Layer Display Names
VALIDATION_LAYER_NAMES: Final[dict[str, str]] = {
    VALIDATION_LAYER_EXTERNAL_TOOLS: "External Tools Validation",
    VALIDATION_LAYER_STANDARD: "Standard WHL Validation",
    VALIDATION_LAYER_MIRI: "MIRI Compliance Validation",
    VALIDATION_LAYER_QUALITY: "SDK Quality Assessment",
    VALIDATION_LAYER_BEST_PRACTICES: "Best Practices Validation",
}

# Package Types
PACKAGE_TYPE_WHEEL: Final[str] = "wheel"
PACKAGE_TYPE_SOURCE: Final[str] = "source"
PACKAGE_TYPE_INSTALLED: Final[str] = "installed_package"

# Validation Status
VALIDATION_STATUS_PASSED: Final[str] = "passed"
VALIDATION_STATUS_FAILED: Final[str] = "failed"
VALIDATION_STATUS_SKIPPED: Final[str] = "skipped"
VALIDATION_STATUS_ERROR: Final[str] = "error"

# Rule Categories (from RuleCategory enum)
RULE_CATEGORY_METADATA: Final[str] = "metadata"
RULE_CATEGORY_STRUCTURE: Final[str] = "structure"
RULE_CATEGORY_DOCUMENTATION: Final[str] = "documentation"
RULE_CATEGORY_SECURITY: Final[str] = "security"
RULE_CATEGORY_QUALITY: Final[str] = "quality"
RULE_CATEGORY_COMPATIBILITY: Final[str] = "compatibility"
RULE_CATEGORY_PERFORMANCE: Final[str] = "performance"
RULE_CATEGORY_ACCESSIBILITY: Final[str] = "accessibility"
RULE_CATEGORY_MIRI_MANIFEST: Final[str] = "miri-manifest"
RULE_CATEGORY_MIRI_MIGRATION: Final[str] = "miri-migration"
RULE_CATEGORY_MIRI_PATTERNS: Final[str] = "miri-patterns"

# Rule Severity Levels (from RuleSeverity enum)
RULE_SEVERITY_CRITICAL: Final[str] = "critical"
RULE_SEVERITY_ERROR: Final[str] = "error"
RULE_SEVERITY_WARNING: Final[str] = "warning"
RULE_SEVERITY_INFO: Final[str] = "info"
RULE_SEVERITY_HINT: Final[str] = "hint"

# Violation Categories
VIOLATION_CATEGORY_METADATA: Final[str] = "metadata"
VIOLATION_CATEGORY_STRUCTURE: Final[str] = "structure"
VIOLATION_CATEGORY_DOCUMENTATION: Final[str] = "documentation"
VIOLATION_CATEGORY_SECURITY: Final[str] = "security"
VIOLATION_CATEGORY_QUALITY: Final[str] = "quality"
VIOLATION_CATEGORY_COMPATIBILITY: Final[str] = "compatibility"
VIOLATION_CATEGORY_PERFORMANCE: Final[str] = "performance"
VIOLATION_CATEGORY_MIRI_COMPLIANCE: Final[str] = "miri_compliance"
VIOLATION_CATEGORY_BEST_PRACTICES: Final[str] = "best_practices"
VIOLATION_CATEGORY_GENERAL_OTHER: Final[str] = "general_other"

# Violation Severity Levels (numeric)
VIOLATION_SEVERITY_LOW: Final[int] = 1
VIOLATION_SEVERITY_MINOR: Final[int] = 2
VIOLATION_SEVERITY_MEDIUM: Final[int] = 3
VIOLATION_SEVERITY_HIGH: Final[int] = 4
VIOLATION_SEVERITY_CRITICAL: Final[int] = 5
