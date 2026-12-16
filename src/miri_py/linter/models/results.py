"""Data models for MIRI linter validation results.

This module defines comprehensive Pydantic models for all validation results,
providing type safety and structured data for the linter system.
"""

from collections.abc import Iterable
from datetime import datetime
from enum import StrEnum
from pathlib import Path
from typing import TYPE_CHECKING, Final, Protocol, runtime_checkable

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
)

from ..constants.validation import PackageType

# A ratio becomes a percentage by this factor, and a percentage does not
# exceed this. Both were written as bare 100 / 100.0 at the sites that
# derived coverage.
PERCENTAGE_MULTIPLIER: Final[float] = 100.0
MAX_PERCENTAGE: Final[float] = 100.0

# Where each improvement suggestion starts being worth making. The test
# coverage target was written twice on adjacent lines — once in the
# comparison, once spelled into the message the reader sees — so the
# advice could disagree with the rule that produced it.
MIRI_COMPLIANCE_TARGET: Final[float] = 75.0
TEST_COVERAGE_TARGET: Final[float] = 80.0
DOCSTRING_COVERAGE_TARGET: Final[float] = 90.0
NO_VULNERABILITIES: Final[int] = 0

# How many suggestions a report carries.
MAX_SUGGESTIONS: Final[int] = 10

if TYPE_CHECKING:
    pass


@runtime_checkable
class ReportableIssue(Protocol):
    """What `record_issues` needs from whatever it is handed.

    It reads a severity and a message and nothing else. A Protocol says
    that, and keeps the models package from importing the rules package
    to name a concrete class.
    """

    @property
    def severity(self) -> str:
        """The issue's severity, as a string or an enum member."""
        ...

    @property
    def message(self) -> str:
        """What to report."""
        ...


class FoundFile(BaseModel):
    """One MIRI metadata file that was located.

    Four keys, built at a single call site and carried as
    `dict[str, dict[str, Any]]`.

    Attributes:
        path: Where the file is.
        description: What the file is for.
        size: Its size in bytes.
        exists: Whether it is present. Always True — the map only holds
            files that were found — and kept because it is published.
    """

    model_config = ConfigDict(extra="allow")

    path: str = Field(default="")
    description: str = Field(default="")
    size: int = Field(default=0, ge=0)
    exists: bool = Field(default=True)


class ComplianceLevel(StrEnum):
    """MIRI compliance levels, each carrying the score it starts at.

    The boundaries were written twice: as bare numbers in an if/elif
    chain, and again as trailing comments on the members (`# 75-90%`).
    Two spellings of one set of numbers, and only one of them ran — a
    comment cannot be wrong loudly.

    Each member owns its floor now, so the band and the name cannot
    drift apart, and `from_percentage` reads the bands rather than
    restating them.

    Attributes:
        floor: The lowest percentage that earns this level.
    """

    floor: float

    def __new__(cls, value: str, floor: float) -> "ComplianceLevel":
        """Build a member carrying its band floor.

        Args:
            value: The level's wire name, unchanged.
            floor: The lowest percentage that earns it.

        Returns:
            The member.
        """
        member = str.__new__(cls, value)
        member._value_ = value
        member.floor = floor
        return member

    NONE = ("none", 0.0)
    BASIC = ("basic", 25.0)
    STANDARD = ("standard", 50.0)
    ENHANCED = ("enhanced", 75.0)
    EXEMPLARY = ("exemplary", 90.0)

    @classmethod
    def from_percentage(cls, percentage: float) -> "ComplianceLevel":
        """The level a score earns.

        Args:
            percentage: Score from 0-100.

        Returns:
            The highest level whose floor the score reaches, or NONE
            when it reaches none of them.
        """
        for level in LEVELS_BY_FLOOR_DESCENDING:
            if percentage >= level.floor:
                return level
        return cls.NONE


class ValidationProfile(BaseModel):
    """Validation profile defining rules and criteria for validation."""

    name: str = Field(..., description="Profile name")
    description: str = Field(..., description="Profile description")
    version: str = Field(..., description="Profile version")
    applies_to: list[str] = Field(
        ..., description="Package types this profile applies to"
    )
    rule_codes: list[str] = Field(
        default_factory=list, description="Specific rule codes to include"
    )
    categories: list[str] = Field(
        default_factory=list, description="Rule categories to include"
    )
    tags: list[str] = Field(default_factory=list, description="Rule tags to include")
    target_score: float | None = Field(None, description="Target validation score")

    def applies_to_package_type(self, package_type: str) -> bool:
        """Whether this profile covers a kind of package.

        `profile_loader` asked `package_type not in profile.applies_to`
        at the call site, so the profile's own rule about what it covers
        lived outside it.

        Args:
            package_type: The kind of artifact being validated.

        Returns:
            True when this profile applies.
        """
        return package_type in self.applies_to


# Severities that make an issue an error rather than a warning. Was a
# bare list literal repeated in six copies of the same loop.
# Weight of each validation layer in the pre-penalty base score. They
# sum to 1.0, which `test_layer_weights_sum_to_one` holds them to — a set
# that does not is not a weighted mean, and the resulting "score out of
# 100" would silently stop being one.
LAYER_WEIGHT_STANDARD_WHL: Final[float] = 0.15
LAYER_WEIGHT_EXTERNAL_TOOLS: Final[float] = 0.15
LAYER_WEIGHT_MIRI_COMPLIANCE: Final[float] = 0.25
LAYER_WEIGHT_QUALITY: Final[float] = 0.20
LAYER_WEIGHT_BEST_PRACTICES: Final[float] = 0.15
LAYER_WEIGHT_CHANGELOG: Final[float] = 0.10

LAYER_WEIGHTS: Final[tuple[float, ...]] = (
    LAYER_WEIGHT_STANDARD_WHL,
    LAYER_WEIGHT_EXTERNAL_TOOLS,
    LAYER_WEIGHT_MIRI_COMPLIANCE,
    LAYER_WEIGHT_QUALITY,
    LAYER_WEIGHT_BEST_PRACTICES,
    LAYER_WEIGHT_CHANGELOG,
)

ERROR_SEVERITIES: Final[frozenset[str]] = frozenset({"critical", "error"})

# How a critical error announces itself inside a message string. Was a
# bare literal in a comprehension at one call site.
CRITICAL_MARKER: Final[str] = "CRITICAL"


class ValidationResult(BaseModel):
    """Base validation result model."""

    is_valid: bool = Field(..., description="Whether validation passed")
    score: float = Field(..., ge=0, le=100, description="Validation score (0-100)")
    errors: list[str] = Field(default_factory=list, description="Validation errors")
    warnings: list[str] = Field(default_factory=list, description="Validation warnings")
    suggestions: list[str] = Field(
        default_factory=list, description="Improvement suggestions"
    )

    @property
    def has_issues(self) -> bool:
        """Check if there are any errors or warnings."""
        return bool(self.errors or self.warnings)

    def measured(self) -> bool:
        """Whether `score` reflects anything this layer measured.

        A layer that measured nothing still has to carry a number in
        `score`, which is required. This says whether the number means
        anything, and the blend in `LinterReport.base_score` leaves the
        layer out when it does not.

        Returns:
            True unless the layer says otherwise.
        """
        return True

    def add_error(self, message: str) -> None:
        """Add an error message and mark as invalid."""
        self.errors.append(message)
        self.is_valid = False

    def add_warning(self, message: str) -> None:
        """Add a warning message."""
        self.warnings.append(message)

    def add_suggestion(self, message: str) -> None:
        """Add an improvement suggestion."""
        self.suggestions.append(message)

    def error_messages(self) -> tuple[str, ...]:
        """This result's errors, for a caller that renders them.

        Returns a tuple, which is the point. A caller handed the list
        can append to it — and callers did, at twelve sites, until
        `record_issues` took that back. Handing out an immutable copy
        makes the reach-through impossible rather than discouraged, and
        leaves the representation free to change without breaking anyone.

        Returns:
            The error messages, in the order recorded.
        """
        return tuple(self.errors)

    def warning_messages(self) -> tuple[str, ...]:
        """This result's warnings, for a caller that renders them.

        Returns:
            The warning messages, in the order recorded.
        """
        return tuple(self.warnings)

    def absorb(self, other: "ValidationResult") -> None:
        """Fold another result's messages into this one.

        Merging was done by three `extend` calls from outside — one per
        collection — which is three chances to forget the third. It had
        already happened: one merge site folds errors, warnings AND
        suggestions, the other folds only errors and warnings, so a
        sub-validator's suggestions were being dropped depending on which
        merge ran.

        Whether that omission was deliberate is not recoverable from the
        code, so this method takes all three and the caller no longer
        chooses. If a caller ever needs to merge selectively, that is a
        named argument here rather than a partial copy of the loop.

        Args:
            other: The sub-validator's result to fold in.
        """
        self.errors.extend(other.errors)
        self.warnings.extend(other.warnings)
        self.suggestions.extend(other.suggestions)

    def has_critical_errors(self) -> bool:
        """Whether any recorded error is marked critical.

        Was a comprehension over this object's `errors` written at the
        call site, with "CRITICAL" as a bare literal inside it. The
        marker is this type's business — a caller that spells it
        differently gets a silently wrong answer, and nothing would say
        so.

        Returns:
            True when at least one error carries the critical marker.
        """
        return any(CRITICAL_MARKER in message.upper() for message in self.errors)

    def record_issues(
        self, issues: Iterable[ReportableIssue], *, invalidates_on_error: bool = True
    ) -> None:
        """Fold a validator's issues into this layer's result.

        `add_error` and `add_warning` already existed and were bypassed
        at twelve call sites, which hand-rolled the same severity sort
        into `errors.append` / `warnings.append`. A method nobody routes
        through protects nothing: four of those copies set `is_valid`
        alongside the append and two did not, so two layers silently
        stopped being invalidated by their own errors.

        That divergence is preserved rather than corrected here — see
        `invalidates_on_error`. Changing which layers invalidate would
        move scores, and a refactor is the wrong place to do it.

        Args:
            issues: The validator's issues. Each carries a severity
                and a message; `ReportableIssue` names exactly those
                two, which is all this loop reads.
            invalidates_on_error: Whether an error marks the layer
                invalid. True is the behaviour `add_error` documents;
                False preserves the two layers that never did it.
        """
        for issue in issues:
            # `RuleSeverity` is a StrEnum, so a member *is* a str and the
            # `.value` branch this used to carry could never run. The
            # comment on the parameter said severity "may be a string or
            # an enum"; for a StrEnum those are the same thing.
            severity = str(issue.severity)
            if severity in ERROR_SEVERITIES:
                if invalidates_on_error:
                    self.add_error(issue.message)
                else:
                    self.errors.append(issue.message)
            else:
                self.add_warning(issue.message)


class PackageInfo(BaseModel):
    """Information about the package being validated."""

    name: str = Field(..., description="Package name")
    version: str = Field(..., description="Package version")
    path: Path = Field(..., description="Path to package file or directory")
    package_type: PackageType = Field(..., description="What kind of thing this is")
    size_bytes: int = Field(..., ge=0, description="Package size in bytes")
    created_at: datetime | None = Field(None, description="Package creation time")

    @property
    def is_wheel(self) -> bool:
        """Whether this is a built wheel.

        Callers compared `package_type == "wheel"` at the call site. A
        classification spelled at call sites is eventually spelled
        differently at call sites — which is how the detector and the
        rules came to disagree about what "installed" is called.

        Returns:
            True for a wheel.
        """
        return self.package_type is PackageType.WHEEL

    @property
    def is_source(self) -> bool:
        """Whether this is a source tree.

        Returns:
            True for a source checkout.
        """
        return self.package_type is PackageType.SOURCE

    @property
    def is_installed(self) -> bool:
        """Whether this is an installed distribution.

        Returns:
            True for a package found in site-packages.
        """
        return self.package_type is PackageType.INSTALLED

    def matches(self, applies_to: list[str]) -> bool:
        """Whether a rule declaring `applies_to` covers this package.

        The one place the two vocabularies meet. It was
        `if package_info.package_type not in rule.applies_to` at the call
        site, comparing a detector string against a rule-definition
        string with nothing holding them to the same spelling.

        Args:
            applies_to: The rule's declared package kinds.

        Returns:
            True when the rule applies.
        """
        return self.package_type.value in applies_to

    model_config = ConfigDict(arbitrary_types_allowed=True)


# The levels, highest floor first — the order `from_percentage` asks in.
LEVELS_BY_FLOOR_DESCENDING: Final[tuple[ComplianceLevel, ...]] = tuple(
    sorted(ComplianceLevel, key=lambda level: level.floor, reverse=True)
)


# Import the actual ChangelogValidationResult from the validator


# NOTE: LinterReport.model_rebuild() runs at the bottom of
# validators/changelog_validator.py — the module that defines
# ChangelogValidationResult, and so the only one whose namespace can
# resolve the forward reference below.
