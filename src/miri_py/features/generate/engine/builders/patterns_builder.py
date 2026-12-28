"""Usage patterns builder for the MIRI Standard.

Builds usage-patterns.json files from extracted code patterns. Learning-path
time totals aggregate only the estimates the patterns themselves declare;
nothing is defaulted or invented for patterns that declare none.
"""

from __future__ import annotations

import re
from collections.abc import Sequence
from enum import Enum
from typing import Final

from pydantic import BaseModel, ConfigDict, Field

from .....constants.metadata import LearnerLevel
from .....core.json_types import JsonObject
from .....core.timestamps import utc_stamp

USAGE_PATTERNS_SCHEMA_URL: Final[str] = (
    "https://miri-whl.github.io/schemas/usage-patterns-v1.json"
)
USAGE_PATTERNS_VERSION: Final[str] = "1.0"

DEFAULT_CATEGORY: Final[str] = "general"
MINUTES_PER_HOUR: Final[int] = 60

# Matches the leading number of a declared "NN minutes" estimate.
_MINUTES_PATTERN: Final[re.Pattern[str]] = re.compile(r"(\d+)\s*minute")


class ExtractedPattern(BaseModel):
    """The slice of one extracted pattern this builder reads.

    Extractor fields the builder does not consume (code, description,
    expected output, …) are preserved via extra="allow" and pass through
    to the document untouched.
    """

    model_config = ConfigDict(frozen=True, extra="allow")

    id: str = Field(default="")
    category: str = Field(default=DEFAULT_CATEGORY)
    complexity: LearnerLevel = Field(default=LearnerLevel.BEGINNER)
    estimated_time: str = Field(default="")
    #: Read, not merely passed through. `extra="allow"` would carry it
    #: to the document untouched, but §4.2.1 says the published
    #: `learning_paths[*].patterns` array MUST be consistent with the
    #: orders its patterns declare, and only this builder writes that
    #: array.
    order: int | None = Field(default=None, ge=0)


def _in_declared_order(patterns: list[ExtractedPattern]) -> list[ExtractedPattern]:
    """Patterns of one complexity level, in the order they declare.

    §4.2.1: the published `learning_paths[*].patterns` array must be
    consistent with the `order` its patterns declare. Lower first, and
    a pattern declaring none sorts AFTER every one that does, so the
    majority who say nothing cannot displace the few who do. An absent
    order is not zero.

    Ordering only happens WITHIN a level, because `complexity` already
    answers the coarse question and two fields deciding one order is
    how they come to disagree.

    Args:
        patterns: Patterns sharing one complexity level, in the order
            the extractor found them.

    Returns:
        The same patterns, reordered. Python's sort is stable, so
        patterns that declare nothing keep the extractor's order, which
        is itself the sorted directory walk rather than the filesystem's
        (reported as C15).
    """
    return sorted(
        patterns,
        key=lambda pattern: (pattern.order is None, pattern.order or 0),
    )


class PatternCategory(BaseModel):
    """One category grouping (schema definition category)."""

    model_config = ConfigDict(frozen=True)

    name: str = Field(default="")
    description: str = Field(default="")
    patterns: list[str] = Field(default_factory=list)


class LearningPathKind(Enum):
    """The three progressions this builder publishes, and their copy.

    The keys were three string literals used as dict subscripts, and the
    name and description beside each were written out at the same three
    sites — so a path's id, title and blurb lived in three places with
    nothing relating them. `usage-patterns-v1.json` leaves the keys
    free-form (`patternProperties: ^[a-z_][a-z0-9_]*$`), which is why
    nothing caught that; the closed set is ours, not the schema's, and
    this is where it is closed.

    Attributes:
        key: The document key, which must match the schema's pattern.
        title: The path's display name.
        description: What the path is for.
    """

    BEGINNER = (
        "beginner",
        "Beginner Path",
        "Essential patterns for getting started",
    )
    COMPLETE = (
        "complete",
        "Complete Guide",
        "Full progression from basics to advanced usage",
    )
    PRODUCTION = (
        "production",
        "Production Ready",
        "Patterns for production deployment",
    )

    def __init__(self, key: str, title: str, description: str) -> None:
        """Attach this path's key and copy.

        Args:
            key: The document key.
            title: The display name.
            description: What the path is for.
        """
        self.key = key
        self.title = title
        self.description = description


def _format_minutes(total_minutes: int) -> str:
    """Format a minute total as a human-readable duration.

    Args:
        total_minutes: The total in minutes.

    Returns:
        "N minutes", "H hour(s)", or "H hour(s) M minutes".
    """
    if total_minutes < MINUTES_PER_HOUR:
        return f"{total_minutes} minutes"
    hours, minutes = divmod(total_minutes, MINUTES_PER_HOUR)
    hours_label = f"{hours} hour{'s' if hours > 1 else ''}"
    if minutes == 0:
        return hours_label
    return f"{hours_label} {minutes} minutes"


def _declared_total_time(patterns: list[ExtractedPattern]) -> str | None:
    """Sum the time estimates the patterns themselves declare.

    Patterns without a parseable "NN minutes" estimate contribute
    nothing — no default minutes are invented for them.

    Args:
        patterns: The patterns of one learning path.

    Returns:
        The formatted total, or None when no pattern declares one.
    """
    total_minutes = 0
    declared = False
    for pattern in patterns:
        match = _MINUTES_PATTERN.search(pattern.estimated_time)
        if match:
            total_minutes += int(match.group(1))
            declared = True
    if not declared:
        return None
    return _format_minutes(total_minutes)


class LearningPath(BaseModel):
    """One learning progression (schema definition learning_path).

    estimated_total_time is present only when at least one pattern in the
    path declares its own estimate — totals are never invented.
    """

    model_config = ConfigDict(frozen=True)

    name: str = Field(default="")
    description: str = Field(default="")
    patterns: list[str] = Field(default_factory=list)
    estimated_total_time: str | None = Field(default=None)

    @classmethod
    def from_kind(
        cls, kind: LearningPathKind, included: list[ExtractedPattern]
    ) -> LearningPath:
        """One progression over the patterns it includes.

        Args:
            kind: Which progression, with its published name and copy.
            included: Its patterns, in the order a reader takes them.

        Returns:
            The path.
        """
        return cls(
            name=kind.title,
            description=kind.description,
            patterns=[pattern.id for pattern in included],
            estimated_total_time=_declared_total_time(included),
        )


class UsagePatternsDocument(BaseModel):
    """The full usage-patterns-v1 document.

    The patterns list is boundary data from the example extractor and is
    passed through untouched.
    """

    model_config = ConfigDict(frozen=True, populate_by_name=True)

    schema_url: str = Field(default=USAGE_PATTERNS_SCHEMA_URL, alias="$schema")
    version: str = Field(default=USAGE_PATTERNS_VERSION)
    generated_at: str = Field(default="")
    patterns: list[ExtractedPattern] = Field(default_factory=list)
    categories: dict[str, PatternCategory] = Field(default_factory=dict)
    learning_paths: dict[str, LearningPath] = Field(default_factory=dict)


class PatternsBuilder:
    """Build usage patterns from extracted code patterns."""

    def build_patterns(
        self,
        patterns: Sequence[ExtractedPattern] | Sequence[JsonObject],
        include_complexity: bool = True,
    ) -> JsonObject:
        """Build the complete usage patterns document.

        Args:
            patterns: Extracted patterns; raw extractor dicts are parsed
                into the typed slice at this boundary (unused extractor
                fields pass through untouched).
            include_complexity: Kept for caller compatibility; complexity
                labels arrive already embedded in the patterns.

        Returns:
            The document as a JSON-ready dict (boundary output).
        """
        typed = [
            p if isinstance(p, ExtractedPattern) else ExtractedPattern.model_validate(p)
            for p in patterns
        ]
        document = UsagePatternsDocument(
            generated_at=utc_stamp(),
            patterns=typed,
            categories=self._build_categories(typed),
            learning_paths=self._build_learning_paths(typed),
        )
        return document.model_dump(by_alias=True, exclude_none=True, mode="json")

    def _build_categories(
        self, patterns: list[ExtractedPattern]
    ) -> dict[str, PatternCategory]:
        """Group patterns into categories by their declared category field.

        Args:
            patterns: Extracted patterns.

        Returns:
            Categories keyed by category id; patterns without a category
            fall into the default one.
        """
        grouped: dict[str, list[str]] = {}
        for pattern in patterns:
            grouped.setdefault(pattern.category, []).append(pattern.id)

        return {
            category: PatternCategory(
                name=category.replace("_", " ").title(),
                description=f"Patterns for {category.replace('_', ' ')} operations",
                patterns=pattern_ids,
            )
            for category, pattern_ids in grouped.items()
        }

    def _build_learning_paths(
        self, patterns: list[ExtractedPattern]
    ) -> dict[str, LearningPath]:
        """Build learning progressions from the patterns' complexity labels.

        Args:
            patterns: Extracted patterns.

        Returns:
            Learning paths keyed by path id; only non-empty paths appear.
        """
        by_complexity = {
            level: _in_declared_order([p for p in patterns if p.complexity == level])
            for level in LearnerLevel
        }
        beginner = by_complexity[LearnerLevel.BEGINNER]
        production = (
            by_complexity[LearnerLevel.INTERMEDIATE]
            + by_complexity[LearnerLevel.ADVANCED]
        )
        complete = beginner + production

        # Declared order, because the document's key order is the order
        # a reader meets the paths in.
        members = {
            LearningPathKind.BEGINNER: beginner,
            LearningPathKind.COMPLETE: complete,
            LearningPathKind.PRODUCTION: production,
        }
        return {
            kind.key: LearningPath.from_kind(kind, included)
            for kind, included in members.items()
            if included
        }
