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
from typing import Final

from ..engine.findings import CheckDefinition, Violation
from ..json_types import JsonValue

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
    expectations: dict,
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
    for dotted, expectation in expectations.items():
        actual = dig(document, dotted)
        ((op, wanted),) = expectation.items()
        holds = (
            (op == OP_EQ and actual is not ABSENT and actual == wanted)
            or (op == OP_NE and actual != wanted)
            or (op == OP_IN and actual in wanted)
            or (op == OP_EXISTS and (actual is not ABSENT) is wanted)
            or (
                op == OP_MATCHES
                and isinstance(actual, str)
                and re.search(wanted, actual) is not None
            )
        )
        if not holds:
            shown = "<absent>" if actual is ABSENT else repr(actual)
            violations.append(
                Violation.for_check(
                    definition,
                    f"{dotted}: expected {op} {wanted!r}, got {shown}",
                    location=location,
                )
            )
    return violations
