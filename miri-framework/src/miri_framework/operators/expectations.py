"""The expectation grammar shared by the behavioural operators.

One closed language, used by cli.invoke against process streams and by
mcp.invoke against wire envelopes: dotted-path field assertions with
eq / ne / in / exists / matches, judged into one violation per failure
naming expected and actual. Deliberately without control flow — a rule
that needs comparison across invocations is a rule this language
refuses to express.
"""

from __future__ import annotations

import re
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Final, TypeAlias

from pydantic import TypeAdapter

from ..engine.findings import CheckDefinition, Violation
from ..json_types import JsonObject, JsonValue

OP_EQ: Final[str] = "eq"
OP_NE: Final[str] = "ne"
OP_IN: Final[str] = "in"
OP_EXISTS: Final[str] = "exists"
OP_MATCHES: Final[str] = "matches"


class Absent:
    """The type of a dotted path that resolved to nothing.

    A distinct type rather than ``None`` because JSON ``null`` is a
    real value a rule may assert on; absence is not.
    """


#: Marks a dotted path that resolved to nothing, distinct from None.
ABSENT: Final[Absent] = Absent()

#: A rule's field assertions as written: dotted path to `{op: wanted}`.
FieldExpectations: TypeAlias = Mapping[str, JsonObject]

#: What an `in` expectation lists.
_OPTIONS: Final[TypeAdapter[list[JsonValue]]] = TypeAdapter(list[JsonValue])


@dataclass(frozen=True)
class Expectation:
    """One `{op: wanted}` of a rule.

    Attributes:
        op: The operator.
        wanted: The value it compares with.
    """

    op: str
    wanted: JsonValue

    @classmethod
    def of(cls, written: JsonObject) -> Expectation:
        """Read an expectation as a rule writes it.

        Args:
            written: A mapping of one operator to the value it wants.

        Returns:
            The expectation.

        Raises:
            ValueError: When the mapping doesn't hold exactly one operator.
        """
        ((op, wanted),) = written.items()
        return cls(op=op, wanted=wanted)

    def options(self) -> list[JsonValue]:
        """The values an `in` expectation admits.

        Returns:
            The values.

        Raises:
            ValueError: When what is wanted isn't a list, which the
                operator schema refuses at load.
        """
        return _OPTIONS.validate_python(self.wanted)

    def holds(self, actual: JsonValue | Absent) -> bool:
        """Whether a value meets this expectation.

        Args:
            actual: The value found, or the absent sentinel.

        Returns:
            True when it does. An operator this language doesn't have
            never holds.
        """
        if self.op == OP_EXISTS:
            return (actual is not ABSENT) is self.wanted
        if self.op == OP_NE:
            return actual != self.wanted
        if self.op == OP_EQ:
            return actual is not ABSENT and actual == self.wanted
        if self.op == OP_IN:
            return actual in self.options()
        return (
            self.op == OP_MATCHES
            and isinstance(actual, str)
            and re.search(str(self.wanted), actual) is not None
        )


def dig(document: JsonValue, dotted: str) -> JsonValue | Absent:
    """The value at a dotted path, or the absent sentinel.

    Args:
        document: The parsed document.
        dotted: A path like ``error.code``.

    Returns:
        The value, or ``ABSENT`` when any step is missing.
    """
    node: JsonValue | Absent = document
    for part in dotted.split("."):
        if not isinstance(node, dict) or part not in node:
            return ABSENT
        node = node[part]
    return node


def scalar_at(document: JsonValue, dotted: str) -> str | None:
    """The value at a dotted path as text, when it is a single value.

    Args:
        document: The parsed document.
        dotted: A path like ``identity.version``.

    Returns:
        The value as text; None when the path resolves to nothing, or to
        an object or a list.
    """
    value = dig(document, dotted)
    if value is ABSENT or isinstance(value, dict | list):
        return None
    return str(value)


def field_violations(
    definition: CheckDefinition,
    document: JsonValue,
    expectations: FieldExpectations,
    location: str,
) -> list[Violation]:
    """One violation per dotted-path expectation that does not hold.

    Args:
        definition: The check being evaluated.
        document: The parsed document under judgement.
        expectations: Dotted path -> single-operator mapping.
        location: Where a violation points.

    Returns:
        The violations; empty when every expectation holds.
    """
    violations = []
    for dotted, written in expectations.items():
        actual = dig(document, dotted)
        expectation = Expectation.of(written)
        if expectation.holds(actual):
            continue
        shown = "<absent>" if actual is ABSENT else repr(actual)
        violations.append(
            Violation.for_check(
                definition,
                f"{dotted}: expected {expectation.op} {expectation.wanted!r}, "
                f"got {shown}",
                location=location,
            )
        )
    return violations
