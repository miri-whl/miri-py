"""Assert on a document

Rules do not contain code. They declare what a document or a process
stream must look like, in one closed language shared by every
behavioural operator: dotted paths on the left, a single operator on the
right. `cli.invoke` judges process output with it and `mcp.invoke`
judges wire envelopes with it, which is why both can be reviewed by
someone who has never read either implementation.

The language has no control flow, and that is a design constraint rather
than an omission. A rule needing to compare across two invocations is a
rule this grammar refuses to express, so it cannot quietly become a
program nobody audits.

Usage:
    python -m miri_framework.examples.assert_on_a_document

Steps:
- Load the document.
- State the expectation.
- Report what did not hold.

Category: testing
Complexity: intermediate
Tags: expectations, documents, assertions
Estimated time: 10 minutes
Prerequisites: none
Key points:
- Assert on the shape a document promises, not on incidental key order.
- An absent optional field is a valid document, not a failure.
- Expectations are the grammar tests are written in — keep them declarative.
"""

from __future__ import annotations

from typing import Final

from miri_framework.engine.findings import Severity, Violation
from miri_framework.engine.models import CheckExamples, SeveritySpec
from miri_framework.engine.registry import CheckDefinition
from miri_framework.json_types import JsonValue
from miri_framework.operators.expectations import (
    ABSENT,
    OP_EQ,
    OP_EXISTS,
    OP_IN,
    OP_MATCHES,
    OP_NE,
    Absent,
    FieldExpectations,
    dig,
    field_violations,
)

LOCATION: Final[str] = "agent-metadata/lifecycle.json"

#: The document under judgement, as a rule would find it on the wire.
DOCUMENT: Final[JsonValue] = {
    "package": "demo-sdk",
    "support": {"status": "maintenance", "until": "2027-01-01"},
    "advisories": {"sources": ["https://example.com/demo-sdk/advisories"]},
}


def check() -> CheckDefinition:
    """A definition to attribute violations to.

    A real one is loaded from the committee's YAML; it is built here so
    the example depends on nothing but this package.

    Returns:
        The definition.
    """
    return CheckDefinition(
        id="MIRI-PY-018",
        name="lifecycle.json valid",
        target="wheel",
        status="active",
        added_in="0.6.0",
        level="MUST",
        category="Identity & Security",
        weight=4,
        conditional=False,
        severity=SeveritySpec(default=Severity.HIGH, violation_unit="field"),
        short_description="lifecycle.json valid",
        long_description="lifecycle.json valid",
        examples=CheckExamples(violation="absent status", compliant="declared status"),
        suggested_fix="declare support.status",
        references=[],
    )


def paths() -> list[tuple[str, JsonValue | Absent]]:
    """What a few dotted paths resolve to in the document.

    Returns:
        Each path with its value, or the absent sentinel.
    """
    return [
        (dotted, dig(DOCUMENT, dotted))
        for dotted in (
            "support.status",
            "advisories.sources",
            "support.replaced_by",
        )
    ]


def judge(expectations: FieldExpectations) -> list[Violation]:
    """Apply one expectation block to the document.

    Args:
        expectations: Dotted path to a single-operator mapping.

    Returns:
        One violation per expectation that does not hold.
    """
    return field_violations(check(), DOCUMENT, expectations, LOCATION)


def main() -> None:
    """Resolve some paths, then judge a block that half holds."""
    print("dotted paths resolve, or report absence:")
    for dotted, value in paths():
        # Absence is its own type, not None: JSON null is a real value a
        # rule may assert on, and conflating the two would make
        # `exists: false` and `eq: null` indistinguishable.
        shown = "<absent>" if value is ABSENT else repr(value)
        print(f"  {dotted:24s} {shown}")

    # One path appears once per block: the mapping is keyed by path, so
    # a second entry for the same path would silently replace the first.
    holds: FieldExpectations = {
        "support.status": {OP_IN: ["active", "maintenance"]},
        "support.until": {OP_MATCHES: r"^\d{4}-\d{2}-\d{2}$"},
        "package": {OP_EQ: "demo-sdk"},
        "support.replaced_by": {OP_EXISTS: False},
    }
    fails: FieldExpectations = {
        "support.status": {OP_NE: "maintenance"},
        "advisories.contact": {OP_EXISTS: True},
    }

    print(f"\n{len(holds)} expectation(s) that hold: {len(judge(holds))} violation(s)")

    violations = judge(fails)
    print(f"{len(fails)} that do not, each naming wanted against found:")
    for violation in violations:
        print(f"  [{violation.severity.value}] {violation.message}")

    print(
        f"\nfive operators, no control flow: {OP_EQ}, {OP_NE}, {OP_IN}, "
        f"{OP_EXISTS}, {OP_MATCHES} — a rule that needs more than these "
        "is a rule this language is meant to refuse"
    )


if __name__ == "__main__":
    main()
