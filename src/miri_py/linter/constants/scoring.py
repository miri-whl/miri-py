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
# These three, and the six keys of `PRESET_DISPLAY_NAMES` below, are
# the nine members of `ScoringPreset` — spelled here a second time.
#
# They cannot be taken from the enum: `linter/scoring/__init__.py`
# imports the factory, which imports this module, so reaching
# `..scoring.base` from here closes a cycle. mypy does not see that;
# the interpreter does, immediately.
#
# So the agreement is enforced by a test instead —
# `test_preset_vocabulary.py` asserts every name here is a member and
# every member is named here. That is the same arrangement the health
# profiles use, and for the same reason.
SCORING_METHOD_BALANCED: Final[str] = "package_quality_balanced"
SCORING_METHOD_STRICT: Final[str] = "package_quality_strict"
SCORING_METHOD_PERMISSIVE: Final[str] = "package_quality_lenient"
SCORING_METHOD_SECURITY_FOCUSED: Final[str] = "security_focused"
SCORING_METHOD_DOCUMENTATION_FOCUSED: Final[str] = "documentation_focused"
SCORING_METHOD_MIRI_COMPLIANCE: Final[str] = "miri_compliance"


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
# three. These were a dict literal keyed by strings that had to match
# the factory's preset table with nothing checking that they did. The
# keys are pinned to `ScoringPreset` by `test_preset_vocabulary.py`,
# since the import that would enforce it directly closes a cycle.
PRESET_DISPLAY_NAMES: Final[dict[str, str]] = {
    "nist_compliance": "NIST Compliance Framework",
    "iso27001_audit": "ISO 27001 Audit",
    "devops_monitoring": "DevOps Monitoring",
    "sre_dashboard": "SRE Dashboard",
    "financial_risk": "Financial Risk Assessment",
    "safety_critical": "Safety-Critical Systems",
}


# Score Thresholds

# Compliance Level Mapping
