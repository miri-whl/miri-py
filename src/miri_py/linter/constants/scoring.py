"""Scoring method constants for the MIRI linter."""

from typing import Final

# Scoring Method Names.
#
# `SCORING_METHOD_PERMISSIVE` read "package_quality_permissive"; the
# factory ships "package_quality_lenient", and `report.py` selected it by
# bare literal. So the constant named a preset that does not exist:
# `get_available_scoring_methods` advertised it, and choosing it raised
# `ValueError`. The name here is now the one that ships.
#
# The three below it — security_focused, documentation_focused and
# miri_compliance — are advertised and implemented nowhere. They are
# left named, because naming them is not the bug; see
# `SCORING_METHODS_IMPLEMENTED` for what a caller may actually select.
SCORING_METHOD_BALANCED: Final[str] = "package_quality_balanced"
SCORING_METHOD_STRICT: Final[str] = "package_quality_strict"
SCORING_METHOD_PERMISSIVE: Final[str] = "package_quality_lenient"
SCORING_METHOD_SECURITY_FOCUSED: Final[str] = "security_focused"
SCORING_METHOD_DOCUMENTATION_FOCUSED: Final[str] = "documentation_focused"
SCORING_METHOD_MIRI_COMPLIANCE: Final[str] = "miri_compliance"

# Default Configuration
DEFAULT_SCORING_METHOD: Final[str] = SCORING_METHOD_BALANCED

# Scoring Method Display Names
SCORING_METHOD_DISPLAY_NAMES: Final[dict[str, str]] = {
    SCORING_METHOD_BALANCED: "Package Quality (Balanced)",
    SCORING_METHOD_STRICT: "Package Quality (Strict)",
    SCORING_METHOD_PERMISSIVE: "Package Quality (Lenient)",
    SCORING_METHOD_SECURITY_FOCUSED: "Security Focused",
    SCORING_METHOD_DOCUMENTATION_FOCUSED: "Documentation Focused",
    SCORING_METHOD_MIRI_COMPLIANCE: "MIRI Compliance",
}

# Which of the display names above name something a caller can select.
# The other three are declared and implemented nowhere.
SCORING_METHODS_IMPLEMENTED: Final[frozenset[str]] = frozenset(
    {
        SCORING_METHOD_BALANCED,
        SCORING_METHOD_STRICT,
        SCORING_METHOD_PERMISSIVE,
    }
)

# The industry presets the factory ships beyond the package-quality
# three. These were a dict literal inside `get_available_scoring_methods`
# keyed by strings that had to match the factory's preset table with
# nothing checking that they did.
PRESET_DISPLAY_NAMES: Final[dict[str, str]] = {
    "nist_compliance": "NIST Compliance Framework",
    "iso27001_audit": "ISO 27001 Audit",
    "devops_monitoring": "DevOps Monitoring",
    "sre_dashboard": "SRE Dashboard",
    "financial_risk": "Financial Risk Assessment",
    "safety_critical": "Safety-Critical Systems",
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

# Compliance Level Mapping
