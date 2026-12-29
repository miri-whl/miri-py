"""The example and usage-pattern models the parsers hand the builders.

They are models rather than `TypedDict(total=False)`. A total=False
TypedDict types a dict without constraining it: every key is optional,
so a read type-checks and raises `KeyError`, and a producer that omits a
key is indistinguishable from one that sets it empty. The thirteen such
TypedDicts this module still carried were removed: nothing read or wrote
any of them, and each restated the shape of a published document that a
real model already owns.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from pydantic import BaseModel, ConfigDict, Field, JsonValue

from ....constants.metadata import LearnerLevel
from ....core.json_types import JsonObject

if TYPE_CHECKING:
    # The parsers import this module, so only the type checker reads them.
    from .parsers.example_annotations import ExampleAnnotations


class CodeSection(BaseModel):
    """One runnable block inside an example.

    Attributes:
        code: The block itself.
        language: What it is written in.
        title: What the block is called.
        executable: Whether it is meant to be run.
        line_start: Where it begins in its source, when known.
        line_end: Where it ends, when known.
    """

    model_config = ConfigDict(frozen=True)

    code: str = ""
    language: str = ""
    title: str = ""
    executable: bool = False
    line_start: int | None = None
    line_end: int | None = None


class ExampleMetadata(BaseModel):
    """One example, as the extractors produce it.

    A `TypedDict(total=False)`, which is a dict with an annotation: every
    key optional, so `example["use_case"]` type-checked and raised
    `KeyError` at runtime for any producer that had not set it, and
    `example["validation_status"] = ...` rebound a key rather than
    building a new record. Two of the three producers set nine of the
    ten keys and the third set six.

    Attributes:
        title: What the example is called.
        description: What it shows.
        code_sections: Its runnable blocks.
        complexity: How hard it is, as the assessor labelled it.
        tags: Free-form labels.
        use_case: What it is an example of.
        source_file: Where it came from.
        validation_status: Whether its code parses — "pending" until
            syntax checking runs.
        estimated_time: How long it takes to read, when estimated.
        prerequisites: What a reader needs first.
    """

    model_config = ConfigDict(frozen=True)

    title: str = ""
    description: str = ""
    code_sections: list[CodeSection] = Field(default_factory=list)
    complexity: LearnerLevel = LearnerLevel.BEGINNER
    tags: list[str] = Field(default_factory=list)
    use_case: str = ""
    source_file: str = ""
    validation_status: str = ""
    estimated_time: str | None = None
    prerequisites: list[str] = Field(default_factory=list)

    def validated(self, status: str) -> ExampleMetadata:
        """This example with its syntax verdict recorded.

        Args:
            status: The verdict.

        Returns:
            A new record; this one is unchanged.
        """
        return self.model_copy(update={"validation_status": status})

    def as_pattern_record(self) -> JsonObject:
        """This example as the patterns builder receives it.

        `extract_from_directory` returns a mixed list — pattern records
        for source files, example metadata for documentation — and the
        builder validates whatever it gets into its own slice.
        Unifying those two shapes changes what lands in
        `usage-patterns.json`, which is a decision rather than a
        cleanup, so this reproduces the dict the model replaced:
        `exclude_unset` emits exactly the keys each producer set, and
        no more.

        Returns:
            The record.
        """
        return self.model_dump(mode="json", exclude_unset=True)


class UsagePatternRecord(BaseModel):
    """One entry of `usage-patterns.json`'s `patterns` array.

    `usage-patterns-v1.json` defines all thirteen fields. This was a
    dict literal in the extractor and a four-field slice in the builder
    (`ExtractedPattern`), with the other nine riding through as
    `extra="allow"` — so the document's own shape was written down in
    the schema, half-declared in the builder, and typed out as string
    keys where it is produced.

    `extra="allow"` stays: the extractor adds `complexity_analysis`,
    which the schema permits (`additionalProperties` is unset, so it
    defaults to true) without naming, and a field the schema gains
    before we resync must not be dropped in transit.

    Every field is optional so `exclude_none` omits what a producer did
    not set — which is what an absent key in a dict did.

    Attributes:
        id: The pattern's identifier within the document.
        name: Its display name.
        description: What it demonstrates.
        complexity: The declared difficulty label.
        category: Which grouping it belongs to.
        tags: Free-form labels.
        code: The example source.
        explanation: Steps and key points.
        variations: Alternative spellings of the same pattern.
        related_patterns: Ids of patterns worth reading next.
        prerequisites: What a reader needs first.
        estimated_time: How long it takes, as the pattern declares it.
        order: Where it sits among patterns of EQUAL complexity in a
            learning path, lower first. Added by the schema at standard
            0.9.0 at our request, because `complexity` was the only
            orderable fact a pattern carried and every pattern at one
            level was tied. None where the author declares none, and
            `exclude_none` then omits the key, which is the difference
            the standard rests on: an absent order sorts AFTER every
            declared one, so zero would mean the opposite.
        antipatterns: What not to do. Declared by the schema; this
            producer does not emit it.
    """

    model_config = ConfigDict(frozen=True, extra="allow")

    id: str | None = Field(default=None)
    name: str | None = Field(default=None)
    description: str | None = Field(default=None)
    complexity: LearnerLevel | None = Field(default=None)
    category: str | None = Field(default=None)
    tags: list[str] | None = Field(default=None)
    code: str | None = Field(default=None)
    explanation: JsonObject | None = Field(default=None)
    variations: list[JsonValue] | None = Field(default=None)
    related_patterns: list[str] | None = Field(default=None)
    prerequisites: list[str] | None = Field(default=None)
    estimated_time: str | None = Field(default=None)
    order: int | None = Field(default=None, ge=0)
    antipatterns: list[JsonValue] | None = Field(default=None)

    @classmethod
    def from_annotations(
        cls,
        annotations: ExampleAnnotations,
        *,
        pattern_id: str,
        default_name: str,
        code: str,
        steps: list[str],
        key_points: list[str],
        antipatterns: list[JsonObject],
    ) -> UsagePatternRecord:
        """The record for one example file, from what its docstring declares.

        Args:
            annotations: The docstring's labels, name and description.
            pattern_id: The pattern's identifier.
            default_name: Its display name when the docstring gives none.
            code: The example's source.
            steps: How it works, step by step.
            key_points: What a reader should take away.
            antipatterns: The known-wrong usages it declares. With none, the
                key is left out of the document.

        Returns:
            The record.
        """
        return cls(
            id=pattern_id,
            name=annotations.name or default_name,
            description=annotations.description,
            complexity=annotations.complexity_for(code),
            category=annotations.category,
            tags=annotations.tags,
            code=code,
            explanation={"steps": steps, "key_points": key_points},
            variations=[],
            antipatterns=antipatterns or None,
            related_patterns=annotations.related_patterns,
            prerequisites=annotations.prerequisites,
            estimated_time=annotations.estimated_time,
            order=annotations.order,
        )


class ExamplePattern(BaseModel):
    """A group of examples that share a use case and a complexity.

    Attributes:
        id: The pattern's identifier.
        name: What the group is called.
        description: What it covers.
        examples: The examples in it.
        complexity: The complexity they share.
        category: The use case they share.
        tags: Every tag any member carries.
        estimated_time: How long the group takes to read.
        prerequisites: What a reader needs first.
    """

    model_config = ConfigDict(frozen=True)

    id: str = ""
    name: str = ""
    description: str = ""
    examples: list[ExampleMetadata] = Field(default_factory=list)
    complexity: LearnerLevel = LearnerLevel.BEGINNER
    category: str = ""
    tags: list[str] = Field(default_factory=list)
    estimated_time: str | None = None
    prerequisites: list[str] = Field(default_factory=list)
