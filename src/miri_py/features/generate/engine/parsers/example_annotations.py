"""How an example annotates itself, and how involved it is.

Three groups of logic the extractor kept inline, each of which was a
chain of literals:

* the `Label:` lines a file docstring may declare — six of them, matched
  by a six-arm if/elif chain in which `line.split(":", 1)[1].strip()`
  was written out six times and every branch separately had to remember
  to set `metadata_started`;
* the two ways an example writes its steps, numbered in code comments or
  bulleted under a `Steps:` heading;
* the weights and bands that classify an example's complexity, which
  were bare numbers in a three-arm chain.

Split out because the extractor was over the 700-line cap with them.
"""

from __future__ import annotations

import ast
import re
from dataclasses import dataclass
from enum import StrEnum
from typing import Final

from pydantic import BaseModel, ConfigDict, Field, JsonValue, ValidationError

from .....constants.metadata import (
    LearnerLevel,
)
from .....core.json_types import JsonObject


class ValueShape(StrEnum):
    """How the text after a label's colon becomes its value."""

    TEXT = "text"
    LOWERCASED = "lowercased"
    LIST = "list"
    LIST_UNLESS_NONE = "list_unless_none"
    #: A whole number, or nothing where the text is not one. `Order:`
    #: is the only label where an absent value and a zero mean
    #: different things, so an unparseable one must not become 0:
    #: standard 0.9.0 says a pattern declaring no order sorts AFTER
    #: every equal-complexity pattern that declares one, and 0 would
    #: put it first.
    WHOLE_NUMBER = "whole_number"


# What separates a label from its value, and list items from each other.
LABEL_SEPARATOR: Final[str] = ":"
LIST_SEPARATOR: Final[str] = ","

# `Prerequisites: none` declares that there are none, which is not the
# same as declaring one prerequisite called "none".
NONE_LITERAL: Final[str] = "none"

#: What marks a line as belonging to the block it sits under rather
#: than opening the next one.
INDENTS: Final[frozenset[str]] = frozenset({" ", "\t"})

#: An optional field an author left undeclared. Dropped from the
#: published object, because the schema forbids unknown keys and an
#: empty string is not the same as an absent one.
EMPTY_FIELD: Final[str] = ""


@dataclass(frozen=True)
class DocstringLabel:
    """One `Label:` line the extractor reads out of a file docstring.

    The six of these were a six-arm if/elif chain: each label a bare
    string, `line.split(":", 1)[1].strip()` written out six times, and
    every branch separately responsible for remembering to set
    `metadata_started` — which is what made the chain eight levels deep.

    Attributes:
        label: The text before the colon, as an author writes it.
        field: The key the value is recorded under.
        shape: How the text after the colon becomes the value.
    """

    label: str
    field: str
    shape: ValueShape

    def matches(self, line: str) -> bool:
        """Whether a line declares this label.

        Args:
            line: One stripped docstring line.

        Returns:
            True when the line opens with this label and a colon.
        """
        return line.startswith(f"{self.label}{LABEL_SEPARATOR}")

    def value_in(self, line: str) -> JsonValue:
        """The value this line declares.

        Args:
            line: A line this label matches.

        Returns:
            The parsed value, or None when the line declares an
            explicit absence — recorded by no key at all, as before.
        """
        text = line.split(LABEL_SEPARATOR, 1)[1].strip()

        if self.shape is ValueShape.LOWERCASED:
            return text.lower()

        if self.shape is ValueShape.LIST:
            return [part.strip() for part in text.split(LIST_SEPARATOR)]

        if self.shape is ValueShape.LIST_UNLESS_NONE:
            if text.lower() == NONE_LITERAL:
                return None
            return [part.strip() for part in text.split(LIST_SEPARATOR)]

        if self.shape is ValueShape.WHOLE_NUMBER:
            # A docstring is a foreign document, so a declared order is
            # checked rather than passed along. Anything that is not a
            # non-negative whole number is treated as undeclared, which
            # leaves the field absent and the pattern sorting last
            # among its equals. Publishing 0 instead would put a typo
            # at the front of the learning path.
            return int(text) if text.isdigit() else None

        return text


# The labels a file docstring may declare, in no significant order —
# a line matches at most one.
DOCSTRING_LABELS: Final[tuple[DocstringLabel, ...]] = (
    DocstringLabel("Complexity", "complexity", ValueShape.LOWERCASED),
    DocstringLabel("Category", "category", ValueShape.LOWERCASED),
    DocstringLabel("Tags", "tags", ValueShape.LIST),
    DocstringLabel("Estimated time", "estimated_time", ValueShape.TEXT),
    DocstringLabel("Prerequisites", "prerequisites", ValueShape.LIST_UNLESS_NONE),
    DocstringLabel("Related patterns", "related_patterns", ValueShape.LIST),
    # Added by standard 0.9.0, at our own request: `complexity` was the
    # only orderable fact a pattern carried, so every pattern at one
    # level was tied and the tie went to the directory walk.
    DocstringLabel("Order", "order", ValueShape.WHOLE_NUMBER),
)


# A numbered step written as a code comment: `# 1. Do the thing`.
_NUMBERED_STEP: Final[re.Pattern[str]] = re.compile(
    r"#\s*(?P<number>\d+)\.?\s*(?P<text>.+)"
)

# The docstring headings that open a bulleted list, and the bullet.
#
# Key points are sentences, and a sentence contains commas. Carrying
# them as a comma-separated label split "a real answer, not an error"
# into two points, so they take the shape Steps already had.
STEPS_HEADING: Final[str] = "steps:"
KEY_POINTS_HEADING: Final[str] = "key points:"
#: The negative half of usage guidance, which standard 0.9.0 leaves
#: optional on the producer and MUST-surfaced on the consumer
#: (MIRI-CONSUMER-040). An entry is a bullet plus its own `key: value`
#: lines, because `wrong_code` is code and does not fit one bullet.
ANTIPATTERNS_HEADING: Final[str] = "antipatterns:"
BULLET: Final[str] = "-"

#: Headings that end the description, the way a label does. Without
#: this the description ran on through `Usage:` and the whole `Steps:`
#: list, so every published pattern repeated its own steps as prose
#: before listing them properly.
USAGE_HEADING: Final[str] = "usage:"
DESCRIPTION_ENDINGS: Final[tuple[str, ...]] = (
    USAGE_HEADING,
    STEPS_HEADING,
    KEY_POINTS_HEADING,
    ANTIPATTERNS_HEADING,
)

# What each kind of node contributes to an example's complexity score.
BRANCH_WEIGHT: Final[int] = 1
DEFINITION_WEIGHT: Final[int] = 2
COMPREHENSION_WEIGHT: Final[int] = 1

# The bands, which were bare numbers in the chain that classified them.
BEGINNER_MAX_LINES: Final[int] = 5
INTERMEDIATE_MAX_SCORE: Final[int] = 2
INTERMEDIATE_MAX_LINES: Final[int] = 20


def numbered_steps(content: str) -> list[str]:
    """Steps written as numbered comments in the source.

    Args:
        content: The example's source.

    Returns:
        Each numbered comment, renumbered as it was written.
    """
    steps: list[str] = []
    for line in content.split("\n"):
        match = _NUMBERED_STEP.match(line.strip())
        if not match:
            continue
        steps.append(f"{match.group('number')}. {match.group('text')}")
    return steps


def bulleted_under(docstring: str, heading: str) -> list[str]:
    """The bulleted list under one docstring heading.

    Args:
        docstring: The module docstring.
        heading: The lowercased heading that opens the list.

    Returns:
        Each bullet, in order, ending at the first line that is neither
        a bullet nor blank — so one heading's list cannot run into the
        next heading's.
    """
    items: list[str] = []
    started = False

    for raw_line in docstring.split("\n"):
        line = raw_line.strip()

        if line.lower().startswith(heading):
            started = True
            continue

        if not started:
            continue

        if line.startswith(BULLET):
            items.append(line.removeprefix(BULLET).strip())
            continue

        # The chain here also tested `not line.startswith(" ")`, which
        # a stripped line can never satisfy.
        if line:
            break

    return items


def bulleted_steps(docstring: str) -> list[str]:
    """Steps written as a bulleted list under a `Steps:` heading.

    Args:
        docstring: The module docstring.

    Returns:
        Each step, in order.
    """
    return bulleted_under(docstring, STEPS_HEADING)


def key_points_in(docstring: str) -> list[str]:
    """What a reader should take away, under a `Key points:` heading.

    Args:
        docstring: The module docstring.

    Returns:
        Each point, in order.
    """
    return bulleted_under(docstring, KEY_POINTS_HEADING)


class AntipatternSeverity(StrEnum):
    """The kind of harm an antipattern does.

    `usage-patterns-v1.json` closes this set. A consumer MUST surface
    `correctness` and `security` before emitting matching code
    (MIRI-CONSUMER-040); the other two are advisory.
    """

    CORRECTNESS = "correctness"
    SECURITY = "security"
    PERFORMANCE = "performance"
    STYLE = "style"


class DeclaredAntipattern(BaseModel):
    """One known-wrong usage an example declares about its own surface.

    The schema requires `name` and `why` and forbids unknown keys, so
    this is validated rather than passed along. A docstring is a
    foreign document, and the same reasoning that checks `Order:`
    applies here: an entry that does not carry both required fields is
    dropped, because publishing a half-written warning is worse than
    publishing none.

    Attributes:
        name: Short name for the mistake.
        why: What goes wrong, as a failure mode.
        wrong_code: The incorrect usage, as code.
        right_code: The corrected usage, as code.
        severity: The kind of harm.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    name: str = Field(default="")
    why: str = Field(default="")
    wrong_code: str = Field(default="")
    right_code: str = Field(default="")
    severity: AntipatternSeverity = Field(default=AntipatternSeverity.CORRECTNESS)

    def is_publishable(self) -> bool:
        """Whether both fields the schema requires are present.

        Returns:
            True when `name` and `why` both carry text.
        """
        return bool(self.name.strip()) and bool(self.why.strip())

    def as_document(self) -> JsonObject:
        """This antipattern as the schema spells it.

        Returns:
            The object, with the optional code fields omitted rather
            than emitted empty. `additionalProperties` is false and an
            empty string is not an absent key.
        """
        # Dumped rather than spelled out: the model IS the schema's
        # shape, and writing the five keys again here would be a
        # second statement of it that drifts the first time the schema
        # gains a field. An unset code field dumps as empty and is the
        # only thing dropped; `name` and `why` are guaranteed by
        # `is_publishable` and `severity` always carries a value.
        return {
            key: value
            for key, value in self.model_dump(mode="json").items()
            if value != EMPTY_FIELD
        }


def _antipattern_lines(docstring: str) -> list[str]:
    """The lines of the `Antipatterns:` block, stripped, blank ones left out.

    Args:
        docstring: The module docstring.

    Returns:
        The lines after the heading, up to the end of the block.
    """
    lines: list[str] = []
    started = False
    for raw_line in docstring.split("\n"):
        line = raw_line.strip()
        if line.lower().startswith(ANTIPATTERNS_HEADING):
            started = True
            continue
        if not started or not line:
            continue
        # INDENTATION says where the block ends, and the KEY says
        # whether the entry is well formed. Reading the key for both
        # answered them with one fact: a misspelled field inside an
        # entry was indistinguishable from the next heading, so the
        # entry published with the typo silently dropped.
        if not line.startswith(BULLET) and raw_line[:1] not in INDENTS:
            break
        lines.append(line)
    return lines


def _antipattern_entries(lines: list[str]) -> list[dict[str, str]]:
    """The entries an `Antipatterns:` block declares, not yet validated.

    Args:
        lines: The block's lines.

    Returns:
        One mapping of field to text per entry, in declaration order.
    """
    collected: list[dict[str, str]] = []
    last_field = ""
    for line in lines:
        text = line.removeprefix(BULLET).strip()
        key, separator, value = text.partition(LABEL_SEPARATOR)
        if line.startswith(BULLET) or not collected:
            collected.append({})
            # A bullet with no key has no field for its text to join, and
            # the last one read belongs to the entry before it.
            last_field = ""
        if separator:
            # An unknown field is kept rather than skipped, so `extra=
            # "forbid"` refuses the whole entry. A key the schema does
            # not define is a typo in a warning a reader will be shown
            # verbatim.
            last_field = key.strip().lower().replace(" ", "_")
            collected[-1][last_field] = value.strip()
        elif last_field:
            # A wrapped line continues the field it follows. A `why`
            # worth reading is longer than one docstring line, and
            # truncating it at the wrap would publish half a warning.
            collected[-1][last_field] = f"{collected[-1][last_field]} {text}"
    return collected


def antipatterns_in(docstring: str) -> list[JsonObject]:
    """Known-wrong usages declared under an `Antipatterns:` heading.

    Each entry opens with a bullet carrying its first `key: value`, and
    continues on unbulleted `key: value` lines::

        Antipatterns:
        - name: Gating on the percentage
          severity: correctness
          wrong_code: if report.scores.conformance >= 90: ship()
          why: An unassessed MUST reads as 100%.

    Args:
        docstring: The module docstring.

    Returns:
        One object per publishable entry, in declaration order. An
        entry missing `name` or `why`, or naming a key the schema does
        not define, is dropped rather than published.
    """
    found: list[JsonObject] = []
    for entry in _antipattern_entries(_antipattern_lines(docstring)):
        try:
            declared = DeclaredAntipattern.model_validate(entry)
        except ValidationError:
            # An unknown severity, most likely. The set is closed and a
            # value outside it fails the document's own schema, so the
            # entry is dropped rather than published with a guess.
            continue
        if declared.is_publishable():
            found.append(declared.as_document())
    return found


def complexity_weight(node: ast.AST) -> int:
    """What one node contributes to a complexity score.

    Args:
        node: A node from the example's syntax tree.

    Returns:
        Its weight; zero for nodes that do not count.
    """
    if isinstance(node, ast.If | ast.While | ast.For | ast.Try):
        return BRANCH_WEIGHT
    if isinstance(node, ast.FunctionDef | ast.ClassDef):
        return DEFINITION_WEIGHT
    if isinstance(node, ast.ListComp | ast.DictComp | ast.SetComp):
        return COMPREHENSION_WEIGHT
    return 0


def label_for(line: str) -> DocstringLabel | None:
    """The label a docstring line declares, if it declares one.

    Args:
        line: One stripped docstring line.

    Returns:
        The matching label, or None for prose.
    """
    for label in DOCSTRING_LABELS:
        if label.matches(line):
            return label
    return None


def assess_complexity(code: str) -> LearnerLevel:
    """How involved a code example is, measured from its source.

    Args:
        code: The example's source.

    Returns:
        The level the code measures at. Source that does not parse is
        reported as the simplest level.
    """
    try:
        tree = ast.parse(code)
    except SyntaxError:
        return LearnerLevel.BEGINNER

    score = sum(complexity_weight(node) for node in ast.walk(tree))
    lines = len(code.split("\n"))

    if score == 0 and lines <= BEGINNER_MAX_LINES:
        return LearnerLevel.BEGINNER
    if score <= INTERMEDIATE_MAX_SCORE and lines <= INTERMEDIATE_MAX_LINES:
        return LearnerLevel.INTERMEDIATE
    return LearnerLevel.ADVANCED


def steps_in(content: str, docstring: str | None) -> list[str]:
    """The step-by-step explanation an example carries.

    Args:
        content: The example's source.
        docstring: Its module docstring, when it has one.

    Returns:
        Numbered steps from code comments, or the bulleted steps under a
        `Steps:` heading when the code declares none.
    """
    numbered = numbered_steps(content)
    if numbered:
        return numbered
    if not docstring:
        return []
    return bulleted_steps(docstring)


# What an example's docstring may declare, and what stands when it does
# not. These defaults were written at the read site instead — five
# `.get(key, default)` calls in `example_patterns`, one per field, with
# the key spelled again each time. A default belongs to the field.
DEFAULT_COMPLEXITY: Final[LearnerLevel] = LearnerLevel.BEGINNER

# `metadata_in` builds a mapping keyed by the model's own field names,
# so these two are read in index position and are named rather than
# written out. `DOCSTRING_LABELS` already binds the first to its label.
FIELD_COMPLEXITY: Final[str] = "complexity"
FIELD_UNRECOGNISED_COMPLEXITY: Final[str] = "unrecognised_complexity"
DEFAULT_CATEGORY: Final[str] = "general"
DEFAULT_ESTIMATED_TIME: Final[str] = "unknown"


class ExampleAnnotations(BaseModel):
    """What one example file's docstring declares about itself.

    The label vocabulary is closed — `DOCSTRING_LABELS` names six, and
    the first line and leading prose supply two more — so the shape was
    known and was carried as `JsonObject` anyway. The reader
    then pulled each field back out by string key with its own default,
    which is the same eight names written twice.

    Attributes:
        name: The docstring's first line. Empty when there is no
            docstring, and the caller supplies a name from the filename.
        description: The prose before the first label.
        complexity: How involved the example is. A level, because the
            three schemas that publish one constrain it to exactly
            these three values.
        unrecognised_complexity: What the docstring declared when that
            was not a level, so the caller can measure the code instead
            of publishing a default invented from a typo. None when the
            label was absent or valid — those are different, and only
            the invalid case changes what is published.
        category: What kind of example it is.
        tags: Free-form labels.
        estimated_time: How long it takes to work through.
        prerequisites: What a reader needs first.
        related_patterns: Other examples worth reading with it.
        order: Where this example sits among those of EQUAL complexity
            in a learning path, lower first. None where the docstring
            declares none, and None is not zero: standard 0.9.0 says a
            pattern declaring no order sorts after every
            equal-complexity pattern that declares one, so the many who
            say nothing cannot displace the few who do.
    """

    model_config = ConfigDict(frozen=True)

    name: str = ""
    description: str = ""
    complexity: LearnerLevel = DEFAULT_COMPLEXITY
    unrecognised_complexity: str | None = None
    category: str = DEFAULT_CATEGORY
    tags: list[str] = Field(default_factory=list)
    estimated_time: str = DEFAULT_ESTIMATED_TIME
    prerequisites: list[str] = Field(default_factory=list)
    related_patterns: list[str] = Field(default_factory=list)
    order: int | None = Field(default=None, ge=0)

    def complexity_for(self, code: str) -> LearnerLevel:
        """The level to publish for this example.

        A declared level is used as declared. A declaration that is not
        a level is replaced by what the code measures — measurement
        rather than a value invented from a typo — and an absent label
        keeps the default, because "misspelled" and "not stated" are
        different things to have said.

        Args:
            code: The example's source, measured only when the
                declaration was unusable.

        Returns:
            A level the publishing schemas accept.
        """
        if self.unrecognised_complexity is None:
            return self.complexity
        return assess_complexity(code)

    def named(self, name: str) -> ExampleAnnotations:
        """A copy carrying the name the docstring's first line gives.

        Args:
            name: The first line of the docstring, stripped.

        Returns:
            This model with the name set, or itself when the line is
            empty — the field's default stands rather than being
            overwritten with "".
        """
        return self if not name else self.model_copy(update={"name": name})

    def described(self, description: str) -> ExampleAnnotations:
        """A copy carrying the prose before the first label.

        Args:
            description: The joined prose lines, or "" when the
                docstring has none.

        Returns:
            This model with the description set, or itself when there
            was no prose — which is what the `if description_lines:`
            guard at the call site decided.
        """
        if not description:
            return self
        return self.model_copy(update={"description": description})


def metadata_in(docstring: str | None) -> ExampleAnnotations:
    """The metadata a file docstring declares.

    Args:
        docstring: The module docstring, or None when there is none.

    Returns:
        The declared fields, plus `name` from the first line and
        `description` from the prose before the first label. A file with
        no docstring declares nothing, so every field takes its default.
    """
    labelled: JsonObject = {}

    if not docstring:
        return ExampleAnnotations()

    # `split` always yields at least one element, so the `if lines:`
    # guard the extractor had here could not be false.
    lines = docstring.split("\n")

    description_lines: list[str] = []
    metadata_started = False

    for raw_line in lines[1:]:
        line = raw_line.strip()
        label = label_for(line)

        if label is None:
            # Prose before the first label or heading is the
            # description; anything after it belongs to a field or to a
            # bulleted block, never to the prose.
            if line.lower().startswith(DESCRIPTION_ENDINGS):
                metadata_started = True
                continue
            if line and not metadata_started:
                description_lines.append(line)
            continue

        metadata_started = True
        value = label.value_in(line)
        if value is None:
            continue
        labelled[label.field] = value

    # A docstring is a foreign document, so a declared level is checked
    # rather than passed along. `Complexity: banana` used to validate
    # into a plain `str` field and reach `usage-patterns.json`, where
    # the schema enum rejects it — a document this package generates and
    # then fails itself on MIRI-PY-008.
    declared = labelled.pop(FIELD_COMPLEXITY, None)
    unrecognised: str | None = None
    if isinstance(declared, str):
        level = LearnerLevel.parse(declared)
        if level is None:
            unrecognised = declared
        else:
            labelled[FIELD_COMPLEXITY] = level
    if unrecognised is not None:
        labelled[FIELD_UNRECOGNISED_COMPLEXITY] = unrecognised

    # The labels are the model's own field names, so the parsed mapping
    # validates directly; a label whose value did not parse is absent
    # and the field's default stands. The name and the description are
    # not labels — they come from the docstring's shape — so they are
    # set through the model rather than poked into the mapping under
    # two more string keys.
    return (
        ExampleAnnotations.model_validate(labelled)
        .named(lines[0].strip())
        .described(" ".join(description_lines))
    )
