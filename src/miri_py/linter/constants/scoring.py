"""Scoring method constants for the MIRI linter."""

from typing import Final

# Scoring Method Names
SCORING_METHOD_BALANCED: Final[str] = "package_quality_balanced"
SCORING_METHOD_STRICT: Final[str] = "package_quality_strict"
SCORING_METHOD_PERMISSIVE: Final[str] = "package_quality_permissive"
SCORING_METHOD_SECURITY_FOCUSED: Final[str] = "security_focused"
SCORING_METHOD_DOCUMENTATION_FOCUSED: Final[str] = "documentation_focused"
SCORING_METHOD_MIRI_COMPLIANCE: Final[str] = "miri_compliance"

# Default Configuration
DEFAULT_SCORING_METHOD: Final[str] = SCORING_METHOD_BALANCED

# Scoring Method Display Names
SCORING_METHOD_DISPLAY_NAMES: Final[dict[str, str]] = {
    SCORING_METHOD_BALANCED: "Package Quality (Balanced)",
    SCORING_METHOD_STRICT: "Package Quality (Strict)",
    SCORING_METHOD_PERMISSIVE: "Package Quality (Permissive)",
    SCORING_METHOD_SECURITY_FOCUSED: "Security Focused",
    SCORING_METHOD_DOCUMENTATION_FOCUSED: "Documentation Focused",
    SCORING_METHOD_MIRI_COMPLIANCE: "MIRI Compliance",
}

# Weight Configuration Keys
WEIGHT_KEY_METADATA_COMPLETENESS: Final[str] = "metadata_completeness"
WEIGHT_KEY_SCHEMA_VALIDATION: Final[str] = "schema_validation"
WEIGHT_KEY_API_COVERAGE: Final[str] = "api_coverage"
WEIGHT_KEY_EXAMPLE_QUALITY: Final[str] = "example_quality"
WEIGHT_KEY_CONSISTENCY: Final[str] = "consistency"
WEIGHT_KEY_SECURITY: Final[str] = "security"
WEIGHT_KEY_DOCUMENTATION: Final[str] = "documentation"
WEIGHT_KEY_BEST_PRACTICES: Final[str] = "best_practices"

# Default Weight Values
DEFAULT_WEIGHT_METADATA_COMPLETENESS: Final[float] = 0.30
DEFAULT_WEIGHT_SCHEMA_VALIDATION: Final[float] = 0.25
DEFAULT_WEIGHT_API_COVERAGE: Final[float] = 0.25
DEFAULT_WEIGHT_EXAMPLE_QUALITY: Final[float] = 0.15
DEFAULT_WEIGHT_CONSISTENCY: Final[float] = 0.05

# Score Thresholds
SCORE_THRESHOLD_EXCELLENT: Final[int] = 90
SCORE_THRESHOLD_GOOD: Final[int] = 75
SCORE_THRESHOLD_FAIR: Final[int] = 60
SCORE_THRESHOLD_POOR: Final[int] = 40

# Compliance Level Mapping
COMPLIANCE_LEVEL_NONE: Final[str] = "none"
COMPLIANCE_LEVEL_PARTIAL: Final[str] = "partial"
COMPLIANCE_LEVEL_FULL: Final[str] = "full"
COMPLIANCE_LEVEL_ENHANCED: Final[str] = "enhanced"
