"""Migration guide builder for the MIRI Standard.

Builds migration-guide.json files for version changes. The guide reports
only what the caller evidences (the change lists); summary counts are
derived from those lists, and no synthetic estimates are emitted.
"""

from __future__ import annotations

from datetime import UTC, datetime
from enum import StrEnum
from typing import Final

from packaging.version import InvalidVersion, Version
from pydantic import BaseModel, ConfigDict, Field, JsonValue

MIGRATION_GUIDE_SCHEMA_URL: Final[str] = (
    "https://miri-whl.github.io/schemas/migration-guide-v1.json"
)


class MigrationType(StrEnum):
    """The schema's closed set of version-change categories."""

    MAJOR = "major"
    MINOR = "minor"
    PATCH = "patch"


class MigrationSummary(BaseModel):
    """Aggregate counts for a migration guide, derived from the change lists."""

    model_config = ConfigDict(frozen=True)

    breaking_changes: int = Field(default=0, ge=0)
    new_features: int = Field(default=0, ge=0)
    deprecations: int = Field(default=0, ge=0)


class MigrationGuide(BaseModel):
    """The full migration-guide-v1 document.

    The change lists are boundary data supplied by the caller and are
    passed through untouched; the linter's schema check (MIRI-PY-009)
    validates their item shapes.
    """

    model_config = ConfigDict(frozen=True, populate_by_name=True)

    schema_url: str = Field(default=MIGRATION_GUIDE_SCHEMA_URL, alias="$schema")
    from_version: str = Field(default="")
    to_version: str = Field(default="")
    migration_type: MigrationType = Field(default=MigrationType.MAJOR)
    generated_at: str = Field(default="")
    summary: MigrationSummary = Field(default_factory=MigrationSummary)
    breaking_changes: list[dict[str, JsonValue]] = Field(default_factory=list)
    new_features: list[dict[str, JsonValue]] = Field(default_factory=list)
    deprecations: list[dict[str, JsonValue]] = Field(default_factory=list)
    compatibility: dict[str, JsonValue] = Field(default_factory=dict)


class ChangeSets(BaseModel):
    """The change lists a caller supplies for a migration guide.

    This was `changes: dict[str, Any]`, read back with four constants —
    `CHANGES_KEY_BREAKING` and its three siblings — in front of
    `MigrationGuide`, which already declares those same four fields with
    those same types. The shape was known on both sides of the call and
    stated on neither.

    The items inside each list stay boundary data: their shape varies by
    change type and the standard's own schema check (MIRI-PY-009)
    validates them.

    Attributes:
        breaking_changes: Changes that require caller action.
        new_features: What the release adds.
        deprecations: What it marks for removal.
        compatibility: Free-form compatibility notes.
    """

    model_config = ConfigDict(frozen=True)

    breaking_changes: list[dict[str, JsonValue]] = Field(default_factory=list)
    new_features: list[dict[str, JsonValue]] = Field(default_factory=list)
    deprecations: list[dict[str, JsonValue]] = Field(default_factory=list)
    compatibility: dict[str, JsonValue] = Field(default_factory=dict)


class MigrationBuilder:
    """Build migration guides for version changes."""

    def build_migration_guide(
        self, from_version: str, to_version: str, changes: ChangeSets
    ) -> dict[str, JsonValue]:
        """Build the complete migration guide document.

        Args:
            from_version: Source version (or release line like "2.0.x").
            to_version: Target version.
            changes: The change lists. Their items are boundary data,
                passed through untouched.

        Returns:
            The migration guide as a JSON-ready dict (boundary output).
        """
        breaking = changes.breaking_changes
        features = changes.new_features
        deprecations = changes.deprecations

        guide = MigrationGuide(
            from_version=from_version,
            to_version=to_version,
            migration_type=self._determine_migration_type(from_version, to_version),
            generated_at=datetime.now(UTC).isoformat(timespec="seconds"),
            summary=MigrationSummary(
                breaking_changes=len(breaking),
                new_features=len(features),
                deprecations=len(deprecations),
            ),
            breaking_changes=breaking,
            new_features=features,
            deprecations=deprecations,
            compatibility=changes.compatibility,
        )
        return guide.model_dump(by_alias=True, mode="json")

    def _determine_migration_type(
        self, from_version: str, to_version: str
    ) -> MigrationType:
        """Classify the version change under PEP 440 comparison.

        Args:
            from_version: Source version; a trailing release-line suffix
                (e.g. "2.0.x") is normalized before parsing.
            to_version: Target version.

        Returns:
            The migration type. Unparsable versions classify as MAJOR —
            the conservative reading, since the schema has no "unknown".
        """
        try:
            source = Version(from_version.removesuffix(".x").removesuffix(".*"))
            target = Version(to_version)
        except InvalidVersion:
            return MigrationType.MAJOR
        if target.major > source.major:
            return MigrationType.MAJOR
        if target.minor > source.minor:
            return MigrationType.MINOR
        return MigrationType.PATCH
