"""
Violation analysis and categorization for comprehensive reporting.

Analyzes validation results to provide detailed breakdowns by category,
PEP standards, severity levels, and violation types.
"""

import re
from dataclasses import dataclass, field
from enum import StrEnum
from typing import Final

from ...constants.mappings import CategoryTally, PepTally
from ...constants.validation import (
    MISSING_LICENSE,
    MISSING_PACKAGE_INIT,
    MISSING_README,
    FileRule,
)
from ..models.report import LinterReport

# How a violation announces its severity. Was a bare literal at every
# comparison — thirteen of them in this module alone.
SEVERITY_ERROR: Final[str] = "error"
SEVERITY_WARNING: Final[str] = "warning"


class ViolationCategory(StrEnum):
    """Categories for violation classification."""

    # PEP Standards
    PEP_427 = "pep_427"  # Wheel format
    PEP_440 = "pep_440"  # Version identification
    PEP_508 = "pep_508"  # Dependency specification
    PEP_517 = "pep_517"  # Build system interface
    PEP_518 = "pep_518"  # Build system requirements
    PEP_566 = "pep_566"  # Metadata 2.1
    PEP_621 = "pep_621"  # pyproject.toml metadata
    PEP_639 = "pep_639"  # License clarity

    # File Structure
    FILES_REQUIRED = "files_required"  # README, LICENSE, etc.
    FILES_OPTIONAL = "files_optional"  # CHANGELOG, MANIFEST.in
    FILES_STRUCTURE = "files_structure"  # __init__.py, package layout

    # Code Quality
    QUALITY_TESTING = "quality_testing"  # Test coverage, quality
    QUALITY_DOCS = "quality_docs"  # Documentation quality
    QUALITY_CODE = "quality_code"  # Code quality metrics

    # Security
    SECURITY_VULNS = "security_vulns"  # Known vulnerabilities
    SECURITY_DEPS = "security_deps"  # Insecure dependencies
    SECURITY_GENERAL = "security_general"  # General security issues

    # MIRI Standard
    MIRI_METADATA = "miri_metadata"  # MIRI metadata files
    MIRI_PATTERNS = "miri_patterns"  # Usage patterns
    MIRI_EXAMPLES = "miri_examples"  # Code examples

    # Packaging
    PACKAGING_WHEEL = "packaging_wheel"  # Wheel structure
    PACKAGING_METADATA = "packaging_metadata"  # Package metadata
    PACKAGING_BUILD = "packaging_build"  # Build system

    # General
    GENERAL_OTHER = "general_other"  # Uncategorized


@dataclass
class ViolationItem:
    """Individual violation with categorization."""

    message: str
    code: str | None = None
    category: ViolationCategory = ViolationCategory.GENERAL_OTHER
    pep_number: str | None = None
    severity: str = "error"  # error, warning, info
    layer: str = "unknown"  # standard, miri, quality, practices
    suggestion: str | None = None


@dataclass
class CategoryStats:
    """Statistics for a violation category."""

    category: ViolationCategory
    total_count: int = 0
    error_count: int = 0
    warning_count: int = 0
    violations: list[ViolationItem] = field(default_factory=list)

    def record(self, violation: ViolationItem) -> None:
        """Count one violation into this category.

        Four fields move together — the list, the total, and one of the
        two severity counters — and they were being updated by four
        statements at the call site. A caller doing three of the four
        leaves the stats internally inconsistent, and nothing would say
        so: the numbers would simply be wrong.

        Args:
            violation: The violation to count.
        """
        self.violations.append(violation)
        self.total_count += 1
        if violation.severity == SEVERITY_ERROR:
            self.error_count += 1
        elif violation.severity == SEVERITY_WARNING:
            self.warning_count += 1

    @property
    def display_name(self) -> str:
        """Get human-readable category name."""
        category_names = {
            ViolationCategory.PEP_427: "PEP 427 (Wheel Format)",
            ViolationCategory.PEP_440: "PEP 440 (Version Identification)",
            ViolationCategory.PEP_508: "PEP 508 (Dependency Specification)",
            ViolationCategory.PEP_517: "PEP 517 (Build System Interface)",
            ViolationCategory.PEP_518: "PEP 518 (Build System Requirements)",
            ViolationCategory.PEP_566: "PEP 566 (Metadata 2.1)",
            ViolationCategory.PEP_621: "PEP 621 (pyproject.toml)",
            ViolationCategory.PEP_639: "PEP 639 (License Clarity)",
            ViolationCategory.FILES_REQUIRED: "Required Files",
            ViolationCategory.FILES_OPTIONAL: "Optional Files",
            ViolationCategory.FILES_STRUCTURE: "Package Structure",
            ViolationCategory.QUALITY_TESTING: "Testing & Coverage",
            ViolationCategory.QUALITY_DOCS: "Documentation Quality",
            ViolationCategory.QUALITY_CODE: "Code Quality",
            ViolationCategory.SECURITY_VULNS: "Security Vulnerabilities",
            ViolationCategory.SECURITY_DEPS: "Dependency Security",
            ViolationCategory.SECURITY_GENERAL: "General Security",
            ViolationCategory.MIRI_METADATA: "MIRI Metadata",
            ViolationCategory.MIRI_PATTERNS: "MIRI Usage Patterns",
            ViolationCategory.MIRI_EXAMPLES: "MIRI Examples",
            ViolationCategory.PACKAGING_WHEEL: "Wheel Packaging",
            ViolationCategory.PACKAGING_METADATA: "Package Metadata",
            ViolationCategory.PACKAGING_BUILD: "Build System",
            ViolationCategory.GENERAL_OTHER: "Other Issues",
        }
        return category_names.get(
            self.category, self.category.value.replace("_", " ").title()
        )


@dataclass
class ViolationBreakdown:
    """Complete breakdown of violations by various dimensions."""

    # By category
    by_category: dict[ViolationCategory, CategoryStats] = field(default_factory=dict)

    # By PEP
    by_pep: dict[str, list[ViolationItem]] = field(default_factory=dict)

    # By severity
    by_severity: dict[str, list[ViolationItem]] = field(default_factory=dict)

    # By layer
    by_layer: dict[str, list[ViolationItem]] = field(default_factory=dict)

    # Summary stats
    total_violations: int = 0
    total_errors: int = 0
    total_warnings: int = 0

    def get_pep_summary(self) -> PepTally:
        """Get summary of violations by PEP number."""
        return {pep: len(violations) for pep, violations in self.by_pep.items()}

    def get_category_summary(self) -> CategoryTally:
        """Get summary of violations by category."""
        return {
            stats.display_name: stats.total_count
            for stats in self.by_category.values()
            if stats.total_count > 0
        }

    def get_top_categories(self, limit: int = 5) -> list[CategoryStats]:
        """Get top violation categories by count."""
        return sorted(
            [stats for stats in self.by_category.values() if stats.total_count > 0],
            key=lambda x: x.total_count,
            reverse=True,
        )[:limit]


class ViolationAnalyzer:
    """Analyzes linter reports to categorize and break down violations."""

    def __init__(self) -> None:
        """Initialize violation analyzer."""
        self._category_patterns = self._build_category_patterns()
        self._pep_patterns = self._build_pep_patterns()

    def analyze(self, report: LinterReport) -> ViolationBreakdown:
        """Analyze a linter report and categorize all violations.

        Args:
            report: Linter report to analyze

        Returns:
            Comprehensive violation breakdown
        """
        breakdown = ViolationBreakdown()

        # Collect all violations from all layers
        all_violations = self._collect_violations(report)

        # Categorize each violation
        for violation in all_violations:
            self._categorize_violation(violation)

        # Build breakdown structure
        self._build_breakdown(all_violations, breakdown)

        return breakdown

    def _collect_violations(self, report: LinterReport) -> list[ViolationItem]:
        """Collect all violations from the report."""
        violations = []

        # Standard WHL layer
        for error in report.standard_whl_result.errors:
            violations.append(
                ViolationItem(message=error, severity="error", layer="standard")
            )

        for warning in report.standard_whl_result.warnings:
            violations.append(
                ViolationItem(message=warning, severity="warning", layer="standard")
            )

        # MIRI compliance layer
        for error in report.miri_compliance_result.errors:
            violations.append(
                ViolationItem(message=error, severity="error", layer="miri")
            )

        for warning in report.miri_compliance_result.warnings:
            violations.append(
                ViolationItem(message=warning, severity="warning", layer="miri")
            )

        # Quality assessment layer
        for error in report.quality_assessment_result.errors:
            violations.append(
                ViolationItem(message=error, severity="error", layer="quality")
            )

        for warning in report.quality_assessment_result.warnings:
            violations.append(
                ViolationItem(message=warning, severity="warning", layer="quality")
            )

        # Best practices layer
        for error in report.best_practices_result.errors:
            violations.append(
                ViolationItem(message=error, severity="error", layer="practices")
            )

        for warning in report.best_practices_result.warnings:
            violations.append(
                ViolationItem(message=warning, severity="warning", layer="practices")
            )

        return violations

    def _categorize_violation(self, violation: ViolationItem) -> None:
        """Categorize a single violation."""
        message_lower = violation.message.lower()

        # Extract rule code if present
        code_match = re.search(r"\[([A-Z0-9-]+)\]", violation.message)
        if code_match:
            violation.code = code_match.group(1)

        # Categorize by patterns
        violation.category = self._match_category(message_lower, violation.code)

        # Extract PEP number if applicable
        violation.pep_number = self._extract_pep_number(message_lower, violation.code)

    def _match_category(self, message: str, code: str | None) -> ViolationCategory:
        """Match violation to category based on message and code."""

        # Check code-based patterns first
        if code:
            for category, patterns in self._category_patterns.items():
                if any(pattern in code for pattern in patterns.get("codes", [])):
                    return category

        # Check message-based patterns
        for category, patterns in self._category_patterns.items():
            if any(pattern in message for pattern in patterns.get("messages", [])):
                return category

        return ViolationCategory.GENERAL_OTHER

    def _extract_pep_number(self, message: str, code: str | None) -> str | None:
        """Extract PEP number from violation."""

        # Check code first
        if code:
            for pep_num, patterns in self._pep_patterns.items():
                if any(pattern in code for pattern in patterns):
                    return pep_num

        # Check message
        pep_match = re.search(r"pep\s*(\d+)", message)
        if pep_match:
            return f"PEP {pep_match.group(1)}"

        return None

    def _build_breakdown(
        self, violations: list[ViolationItem], breakdown: ViolationBreakdown
    ) -> None:
        """Build the complete breakdown structure."""

        # Initialize category stats
        for category in ViolationCategory:
            breakdown.by_category[category] = CategoryStats(category=category)

        # Process each violation
        for violation in violations:
            # Update totals
            breakdown.total_violations += 1
            if violation.severity == "error":
                breakdown.total_errors += 1
            elif violation.severity == "warning":
                breakdown.total_warnings += 1

            # Update category stats
            breakdown.by_category[violation.category].record(violation)

            # Update PEP breakdown
            if violation.pep_number:
                if violation.pep_number not in breakdown.by_pep:
                    breakdown.by_pep[violation.pep_number] = []
                breakdown.by_pep[violation.pep_number].append(violation)

            # Update severity breakdown
            if violation.severity not in breakdown.by_severity:
                breakdown.by_severity[violation.severity] = []
            breakdown.by_severity[violation.severity].append(violation)

            # Update layer breakdown
            if violation.layer not in breakdown.by_layer:
                breakdown.by_layer[violation.layer] = []
            breakdown.by_layer[violation.layer].append(violation)

    def _build_category_patterns(self) -> dict[ViolationCategory, dict[str, list[str]]]:
        """Build patterns for categorizing violations."""
        return {
            # PEP Standards
            ViolationCategory.PEP_427: {
                "codes": ["PEP427", "WHEEL"],
                "messages": ["wheel format", "wheel structure", "wheel metadata"],
            },
            ViolationCategory.PEP_440: {
                "codes": ["PEP440"],
                "messages": [
                    "version format",
                    "version identification",
                    "invalid version",
                ],
            },
            ViolationCategory.PEP_508: {
                "codes": ["PEP508"],
                "messages": [
                    "dependency specification",
                    "dependency format",
                    "invalid dependency",
                ],
            },
            ViolationCategory.PEP_517: {
                "codes": ["PEP517"],
                "messages": ["build system interface", "build backend"],
            },
            ViolationCategory.PEP_518: {
                "codes": ["PEP518"],
                "messages": [
                    "build system",
                    "build requirements",
                    "pyproject.toml build",
                ],
            },
            ViolationCategory.PEP_566: {
                "codes": ["PEP566"],
                "messages": [
                    "metadata 2.1",
                    "email format",
                    "required fields",
                    "metadata fields",
                ],
            },
            ViolationCategory.PEP_621: {
                "codes": ["PEP621"],
                "messages": ["pyproject.toml metadata", "project metadata"],
            },
            ViolationCategory.PEP_639: {
                "codes": ["PEP639"],
                "messages": ["license clarity", "license format", "spdx"],
            },
            # File Structure
            ViolationCategory.FILES_REQUIRED: {
                "codes": [
                    str(FileRule.README),
                    str(FileRule.LICENSE),
                    str(FileRule.PACKAGE_INIT),
                ],
                "messages": [
                    MISSING_README,
                    MISSING_LICENSE,
                    MISSING_PACKAGE_INIT,
                ],
            },
            ViolationCategory.FILES_OPTIONAL: {
                "codes": [
                    str(FileRule.CHANGELOG),
                    str(FileRule.MANIFEST),
                    str(FileRule.PYPROJECT),
                ],
                "messages": [
                    "missing changelog",
                    "missing manifest",
                    "missing pyproject",
                ],
            },
            ViolationCategory.FILES_STRUCTURE: {
                "codes": ["STRUCT"],
                "messages": [
                    "package structure",
                    "directory structure",
                    "package layout",
                ],
            },
            # Security
            ViolationCategory.SECURITY_VULNS: {
                "codes": ["SEC-001"],
                "messages": ["security vulnerability", "known vulnerability", "cve"],
            },
            ViolationCategory.SECURITY_DEPS: {
                "codes": ["SEC-002", "SEC-005"],
                "messages": [
                    "insecure dependencies",
                    "deprecated insecure",
                    "vulnerable dependency",
                ],
            },
            ViolationCategory.SECURITY_GENERAL: {
                "codes": ["SEC"],
                "messages": ["security", "insecure", "unsafe"],
            },
            # Quality
            ViolationCategory.QUALITY_TESTING: {
                "codes": ["TEST", "COV"],
                "messages": ["test coverage", "testing", "coverage"],
            },
            ViolationCategory.QUALITY_DOCS: {
                "codes": ["DOC"],
                "messages": ["documentation", "docstring", "docs"],
            },
            ViolationCategory.QUALITY_CODE: {
                "codes": ["QUAL"],
                "messages": ["code quality", "complexity", "maintainability"],
            },
            # MIRI
            ViolationCategory.MIRI_METADATA: {
                "codes": ["MIRI-META"],
                "messages": ["miri metadata", "sdk-manifest", "api-graph"],
            },
            ViolationCategory.MIRI_PATTERNS: {
                "codes": ["MIRI-PAT"],
                "messages": ["usage patterns", "miri patterns"],
            },
            ViolationCategory.MIRI_EXAMPLES: {
                "codes": ["MIRI-EX"],
                "messages": ["miri examples", "code examples"],
            },
            # Packaging
            ViolationCategory.PACKAGING_WHEEL: {
                "codes": ["WHEEL", "PKG"],
                "messages": ["wheel", "packaging", "distribution"],
            },
            ViolationCategory.PACKAGING_METADATA: {
                "codes": ["META"],
                "messages": ["metadata", "package metadata"],
            },
            ViolationCategory.PACKAGING_BUILD: {
                "codes": ["BUILD"],
                "messages": ["build system", "build"],
            },
        }

    def _build_pep_patterns(self) -> dict[str, list[str]]:
        """Build patterns for extracting PEP numbers."""
        return {
            "PEP 427": ["PEP427", "WHEEL"],
            "PEP 440": ["PEP440"],
            "PEP 508": ["PEP508"],
            "PEP 517": ["PEP517"],
            "PEP 518": ["PEP518"],
            "PEP 566": ["PEP566"],
            "PEP 621": ["PEP621"],
            "PEP 639": ["PEP639"],
        }
