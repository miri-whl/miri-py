"""The known-wrong usages an example declares about its own surface.

Read from an `Antipatterns:` heading in the example's docstring. Split out
of `example_annotations.py` for the 700-line cap; that module still exports
every name here.
"""

from __future__ import annotations

from enum import StrEnum
from typing import Final

from pydantic import BaseModel, ConfigDict, Field, ValidationError

from .....core.json_types import JsonObject

# What separates a label from its value.
LABEL_SEPARATOR: Final[str] = ":"

# What opens an item of a list written in a docstring.
BULLET: Final[str] = "-"

#: What marks a line as belonging to the block it sits under rather
#: than opening the next one.
INDENTS: Final[frozenset[str]] = frozenset({" ", "\t"})

#: An optional field an author left undeclared. Dropped from the
#: published object, because the schema forbids unknown keys and an
#: empty string is not the same as an absent one.
EMPTY_FIELD: Final[str] = ""

#: The negative half of usage guidance, which standard 0.9.0 leaves
#: optional on the producer and MUST-surfaced on the consumer
#: (MIRI-CONSUMER-040). An entry is a bullet plus its own `key: value`
#: lines, because `wrong_code` is code and does not fit one bullet.
ANTIPATTERNS_HEADING: Final[str] = "antipatterns:"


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
