"""Migration guide builder for the MIRI Standard.

Builds migration-guide.json files for version changes. The guide reports
only what the caller evidences (the change lists); summary counts are
derived from those lists, and no synthetic estimates are emitted.
"""

from __future__ import annotations

from enum import StrEnum
from typing import Final

from packaging.version import InvalidVersion, Version
from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    JsonValue,
    field_serializer,
)

from miri_framework.foreign import Foreign

from .....core.json_types import JsonObject
from .....core.timestamps import utc_stamp

MIGRATION_GUIDE_SCHEMA_URL: Final[str] = (
    "https://miri-whl.github.io/schemas/migration-guide-v1.json"
)

# `migration-guide-v1.json` constrains the `id` on all three change
# types identically. Declared once here rather than three times, and
# declared at all so a caller learns at construction rather than from a
# linter reading the document back later — if one ever does.
CHANGE_ID_PATTERN: Final[str] = r"^[a-z_][a-z0-9_]*$"

# The guide fields generation owns in a guide it did not write: the
# stamp, the deprecations derived from the markers, and the summary
# count of them. `deprecations` names both the list and its count.
FIELD_GENERATED_AT: Final[str] = "generated_at"
FIELD_SUMMARY: Final[str] = "summary"
FIELD_DEPRECATIONS: Final[str] = "deprecations"

# The last segment of a `from_version` that names a whole release line.
RELEASE_LINE_WILDCARD: Final[str] = "x"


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


class ChangeSeverity(StrEnum):
    """How hard a breaking change is to absorb.

    `migration-guide-v1.json` fixes this enum, and the field was carried
    as a free string inside a `JsonObject` — so `"HIGH"`
    produced a schema-invalid document that nothing rejected until a
    linter read it back, if one ever did.
    """

    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    CRITICAL = "critical"


class ChangeItem(BaseModel):
    """One entry in a migration guide's change lists.

    These lists were `list[JsonObject]`, described as boundary
    data the caller supplies and we pass through. The shape is not the
    caller's, though: `migration-guide-v1.json` defines it, we vendor
    that schema, and `MIRI-PY-009` validates against it. It was known on
    both sides and declared on neither.

    `extra="allow"` keeps the pass-through: a caller carrying a field
    the schema gains before we resync still reaches the output. What
    changes is that the fields the schema *does* define are named, so a
    reader gets them from the type rather than from a writer.

    Only set fields are published, which is what a dict of exactly the
    caller's keys did.
    """

    model_config = ConfigDict(frozen=True, extra="allow")

    def as_item(self) -> JsonObject:
        """This entry as the guide publishes it.

        Returns:
            Only the fields the caller set, plus any extras they carried.
        """
        return self.model_dump(mode="json", exclude_unset=True)


class BreakingChange(ChangeItem):
    """A change that requires caller action.

    Attributes:
        id: The change's identifier within this guide.
        severity: How hard it is to absorb.
        component: What it affects.
        change: What changed.
        reason: Why, when the caller says.
        old_code: The call before.
        new_code: The call after.
        migration_steps: Ordered instructions, when supplied.
        automated_fix: A machine-applicable fix, when one exists.
        affected_patterns: Usage patterns this invalidates.
    """

    id: str = Field(default="", pattern=CHANGE_ID_PATTERN)
    severity: ChangeSeverity = Field(default=ChangeSeverity.MEDIUM)
    component: str = Field(default="")
    change: str = Field(default="")
    reason: str = Field(default="")
    old_code: str = Field(default="")
    new_code: str = Field(default="")
    migration_steps: list[JsonValue] = Field(default_factory=list)
    automated_fix: JsonObject = Field(default_factory=dict)
    affected_patterns: list[JsonValue] = Field(default_factory=list)


class NewFeature(ChangeItem):
    """Something the release adds.

    Attributes:
        id: The feature's identifier within this guide.
        name: What it is called.
        description: What it does.
        example: How to use it, when the caller shows one.
        new_classes: Classes it introduces.
        new_methods: Methods it introduces.
        usage_patterns: Patterns that demonstrate it.
    """

    id: str = Field(default="", pattern=CHANGE_ID_PATTERN)
    name: str = Field(default="")
    description: str = Field(default="")
    example: str = Field(default="")
    new_classes: list[JsonValue] = Field(default_factory=list)
    new_methods: list[JsonValue] = Field(default_factory=list)
    usage_patterns: list[JsonValue] = Field(default_factory=list)


class Deprecation(ChangeItem):
    """Something the release marks for removal.

    Attributes:
        id: The deprecation's identifier within this guide.
        deprecated: What is going away.
        replacement: What to use instead.
        removal_version: When it goes, when the caller commits to one.
        migration: How to move across.
    """

    id: str = Field(default="", pattern=CHANGE_ID_PATTERN)
    deprecated: str = Field(default="")
    replacement: str = Field(default="")
    removal_version: str = Field(default="")
    migration: str = Field(default="")


class DependencyChanges(ChangeItem):
    """How a release moves its dependencies.

    `migration-guide-v1.json` defines this as an object of three string
    arrays. The field carrying it was a bare dict, so a caller passing a
    flat list — which one of this package's own tests did — produced a
    schema-invalid document that nothing rejected.

    Attributes:
        added: Dependencies the release introduces.
        updated: Dependencies whose constraint moved.
        removed: Dependencies the release drops.
    """

    added: list[str] = Field(default_factory=list)
    updated: list[str] = Field(default_factory=list)
    removed: list[str] = Field(default_factory=list)


class CompatibilityInfo(ChangeItem):
    """What the release requires of its environment.

    Attributes:
        python_versions: The interpreters it supports.
        dependencies: What the release adds, updates and drops.
    """

    python_versions: list[str] = Field(default_factory=list)
    dependencies: DependencyChanges = Field(default_factory=DependencyChanges)

    @field_serializer("dependencies")
    def _publish_dependencies(self, changes: DependencyChanges) -> JsonObject:
        """Publish only the dependency lists the caller set.

        Args:
            changes: The dependency block.

        Returns:
            Only what was set on it.
        """
        return changes.as_item()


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
    breaking_changes: list[BreakingChange] = Field(default_factory=list)
    new_features: list[NewFeature] = Field(default_factory=list)
    deprecations: list[Deprecation] = Field(default_factory=list)
    compatibility: CompatibilityInfo = Field(default_factory=CompatibilityInfo)

    @field_serializer("breaking_changes", "new_features", "deprecations")
    def _publish_items(self, items: list[ChangeItem]) -> list[JsonObject]:
        """Publish each entry with only the fields its caller set.

        The document's own top-level fields are all supplied by the
        builder, so the guide dumps without `exclude_unset` — but the
        entries must keep it, because an entry used to be a dict of
        exactly the caller's keys and every optional field was absent
        rather than null.

        Args:
            items: One of the three change lists.

        Returns:
            The entries, each carrying only what was set on it.
        """
        return [item.as_item() for item in items]

    @field_serializer("compatibility")
    def _publish_compatibility(self, info: CompatibilityInfo) -> JsonObject:
        """Publish compatibility with only the fields the caller set.

        Args:
            info: The compatibility block.

        Returns:
            Only what was set on it.
        """
        return info.as_item()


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

    breaking_changes: list[BreakingChange] = Field(default_factory=list)
    new_features: list[NewFeature] = Field(default_factory=list)
    deprecations: list[Deprecation] = Field(default_factory=list)
    compatibility: CompatibilityInfo = Field(default_factory=CompatibilityInfo)


def previous_release_line(version: str) -> str:
    """The release line a first migration guide migrates from.

    A patch release migrates from its own line (`0.11.2` from `0.11.x`)
    and a minor release from the line before it (`0.12.0` from
    `0.11.x`). The first release of a major has no earlier line this can
    name without the index, so it gets its own; the producer corrects it
    once, and generation keeps what they wrote.

    Args:
        version: The release the guide migrates to.

    Returns:
        A `from_version` that migration-guide-v1's pattern accepts.

    Raises:
        ValueError: When the version is not PEP 440.
    """
    try:
        release = Version(version).release
    except InvalidVersion as error:
        raise ValueError(f"version {version!r} is not PEP 440") from error
    major, minor, micro = (*release, 0, 0)[:3]
    if micro == 0 and minor > 0:
        minor -= 1
    return f"{major}.{minor}.{RELEASE_LINE_WILDCARD}"


class GuideSummary(Foreign):
    """The counts at the top of a shipped guide, kept as the producer wrote them."""

    def counting(self, deprecations: int) -> JsonObject:
        """The summary with its deprecation count replaced.

        Args:
            deprecations: How many the guide lists now.

        Returns:
            The summary to write, every other key as it was.
        """
        return {**self.as_written(), FIELD_DEPRECATIONS: deprecations}


class GuideOnDisk(Foreign):
    """A migration guide the package already ships.

    Attributes:
        summary: Its counts, when it has them.
    """

    summary: GuideSummary | None = None

    def with_deprecations(self, derived: list[JsonObject]) -> JsonObject:
        """This guide with its deprecations re-derived and its stamp moved.

        Lifecycle and Security Metadata §6 makes the PEP 702 markers the
        source of truth and the guide's `deprecations` a list derived from
        them, so the list and its summary count are replaced. Everything
        else in the guide is the producer's and is kept, in its own key
        order. A guide that carries no list and has nothing to derive
        keeps having none.

        Args:
            derived: The entries the markers derive.

        Returns:
            The guide to write.
        """
        updated = {**self.as_written(), FIELD_GENERATED_AT: utc_stamp()}
        if not derived and not self.gave(FIELD_DEPRECATIONS):
            return updated
        updated[FIELD_DEPRECATIONS] = list(derived)
        if self.summary is not None:
            updated[FIELD_SUMMARY] = self.summary.counting(len(derived))
        return updated


class MigrationBuilder:
    """Build migration guides for version changes."""

    def build_migration_guide(
        self, from_version: str, to_version: str, changes: ChangeSets
    ) -> JsonObject:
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
            generated_at=utc_stamp(),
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
