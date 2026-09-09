"""What a changelog is, once read: the file, its entries, its quality.

Split out of `changelog_validator.py`, which had reached 827 lines. The
models had to move first: the three analysis classes below them all
return `ChangelogValidationResult`, so extracting those alone would have
left the analysis module importing from the validator module and the
validator importing the analysis classes back.

`PERFECT_SCORE` and `NO_SCORE` live here because both other modules read
them; every other constant sits with the only group that uses it.
"""

from __future__ import annotations

from pathlib import Path
from typing import Final

from pydantic import BaseModel, Field

from ..models.results import ValidationResult

# Every layer here starts from a clean sheet and deducts.
PERFECT_SCORE: Final[float] = 100.0
NO_SCORE: Final[float] = 0.0
# Average characters per change entry, and what each band is worth. A
# one-word entry says nothing; a sentence says something.
DESCRIPTION_DETAILED: Final[int] = 50
DESCRIPTION_ADEQUATE: Final[int] = 30
DESCRIPTION_TERSE: Final[int] = 15
QUALITY_DETAILED: Final[float] = 100.0
QUALITY_ADEQUATE: Final[float] = 75.0
QUALITY_TERSE: Final[float] = 50.0
QUALITY_BARE: Final[float] = 25.0


class ChangelogFile(BaseModel):
    """Information about a detected changelog file."""

    path: Path = Field(..., description="Path to the changelog file")
    filename: str = Field(..., description="Filename of the changelog")
    format_type: str = Field(..., description="File format (md, rst, txt)")
    content: str = Field(..., description="Content of the changelog file")
    size_bytes: int = Field(..., description="File size in bytes")

    model_config = {"arbitrary_types_allowed": True}


def description_quality(average_length: float) -> float:
    """What an average change-description length is worth.

    Args:
        average_length: Mean characters per change description.

    Returns:
        The quality score, in percent.
    """
    if average_length > DESCRIPTION_DETAILED:
        return QUALITY_DETAILED
    if average_length > DESCRIPTION_ADEQUATE:
        return QUALITY_ADEQUATE
    if average_length > DESCRIPTION_TERSE:
        return QUALITY_TERSE
    return QUALITY_BARE


class VersionEntry(BaseModel):
    """Information about a changelog version entry."""

    version: str = Field(..., description="Version number")
    date: str | None = Field(None, description="Release date")
    changes: dict[str, list[str]] = Field(
        default_factory=dict, description="Changes by category"
    )
    has_breaking_changes: bool = Field(False, description="Contains breaking changes")
    migration_guidance: bool = Field(False, description="Includes migration guidance")
    miri_upgrade_notes: bool = Field(
        False, description="Contains MIRI upgrade information"
    )

    def all_changes(self) -> list[str]:
        """Every change this entry lists, across its categories.

        Returns:
            The change descriptions, in category order.
        """
        return [change for changes in self.changes.values() for change in changes]

    def average_change_length(self) -> float:
        """Mean characters per change description.

        The caller was summing lengths across a nested comprehension and
        dividing by a `max(total, 1)` guard, which is this entry's own
        arithmetic rather than the assessor's.

        Returns:
            The mean, or zero when the entry lists no changes.
        """
        changes = self.all_changes()
        if not changes:
            return 0.0
        return sum(len(change) for change in changes) / len(changes)


class QualityMetrics(BaseModel):
    """Changelog content quality metrics."""

    has_date: bool = Field(False, description="Version entry has release date")
    has_categorized_changes: bool = Field(
        False, description="Changes are properly categorized"
    )
    change_description_quality: float = Field(
        0.0, description="Quality score of change descriptions (0-100)"
    )
    breaking_changes_documented: bool = Field(
        False, description="Breaking changes are documented"
    )
    migration_guidance_provided: bool = Field(
        False, description="Migration guidance is provided"
    )

    # MIRI-specific requirements
    miri_upgrade_path_documented: bool = Field(
        False, description="MIRI upgrade path is documented"
    )
    metadata_schema_changes: bool = Field(
        False, description="Metadata schema changes noted"
    )
    agent_compatibility_notes: bool = Field(
        False, description="Agent compatibility information provided"
    )


class MIRIUpgradeAnalysis(BaseModel):
    """Analysis of MIRI-specific upgrade documentation."""

    has_version_migration_guide: bool = Field(
        False, description="Has version migration guide"
    )
    metadata_schema_changes_documented: bool = Field(
        False, description="Metadata schema changes documented"
    )
    breaking_api_changes_explained: bool = Field(
        False, description="Breaking API changes explained"
    )
    agent_compatibility_maintained: bool = Field(
        False, description="Agent compatibility maintained"
    )
    upgrade_automation_provided: bool = Field(
        False, description="Upgrade automation provided"
    )


class BreakingChangeIssue(BaseModel):
    """Information about breaking change documentation issues."""

    change_description: str = Field(
        ..., description="Description of the breaking change"
    )
    missing_migration_guide: bool = Field(
        False, description="Missing migration guidance"
    )
    impact_assessment: str = Field("", description="Impact assessment")
    severity: str = Field("medium", description="Issue severity")


class ChangelogValidationResult(ValidationResult):
    """Results from changelog validation."""

    changelog_files: list[ChangelogFile] = Field(
        default_factory=list, description="Found changelog files"
    )
    version_entries: list[VersionEntry] = Field(
        default_factory=list, description="Parsed version entries"
    )
    quality_metrics: QualityMetrics | None = Field(
        None, description="Content quality assessment"
    )
    miri_upgrade_analysis: MIRIUpgradeAnalysis | None = Field(
        None, description="MIRI upgrade analysis"
    )
    breaking_change_issues: list[BreakingChangeIssue] = Field(
        default_factory=list, description="Breaking change issues"
    )
    version_consistency_score: float = Field(
        0.0, description="Version consistency score (0-100)"
    )
    tool_integration_detected: dict[str, bool] = Field(
        default_factory=dict, description="Detected changelog tools"
    )
