"""The outcomes the cli rules build from the problems they find.

The blocks of `--describe` the identity rules read are modelled in
`operators.described`. A rule reads them through `DescribeReading.blocks`,
which gives nothing when there is no usable document, and then fails with
`DescribeReading.blocks_problem`, as every rule that reads `--describe`
does.
"""

from __future__ import annotations

from ..engine.findings import CheckOutcome, Violation
from ..engine.models import CheckDefinition


def fail(
    definition: CheckDefinition, problems: list[str], location: str
) -> CheckOutcome:
    """A failed outcome with one violation per problem.

    Args:
        definition: The check.
        problems: What fired.
        location: Where in the document.

    Returns:
        The outcome.
    """
    return CheckOutcome.failed(
        definition,
        [
            Violation.for_check(definition, problem, location=location)
            for problem in problems
        ],
    )


def judged(
    definition: CheckDefinition, problems: list[str], location: str
) -> CheckOutcome:
    """Pass when nothing fired, and fail otherwise.

    Args:
        definition: The check.
        problems: What fired.
        location: Where in the document.

    Returns:
        The outcome.
    """
    if problems:
        return fail(definition, problems, location)
    return CheckOutcome.passed(definition)
