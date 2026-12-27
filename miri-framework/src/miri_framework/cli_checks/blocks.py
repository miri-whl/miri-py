"""The outcomes the cli rules build from the problems they find.

The blocks of `--describe` the identity rules read are modelled in
`operators.described`. A rule reads them through `DescribeReading.blocks`,
which gives nothing when there is no usable document, and then answers
with `unreadable`, as every rule that reads `--describe` does: a subject
with no document never let the rule run, and one whose blocks are the
wrong shape failed it.
"""

from __future__ import annotations

from ..engine.findings import CheckOutcome, Violation
from ..engine.models import CheckDefinition
from ..operators.cli_subject import DescribeReading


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


def unreadable(
    definition: CheckDefinition, reading: DescribeReading, location: str
) -> CheckOutcome:
    """The outcome for a rule whose `--describe` gave it nothing to read.

    Args:
        definition: The check.
        reading: The subject's `--describe`, which has no usable document
            or a block of the wrong shape.
        location: Where the outcome points.

    Returns:
        Could not run when the subject printed no document; failed when a
        block the rule reads isn't an object, which is the subject's fault.
    """
    problem = Violation.for_check(
        definition, reading.blocks_problem(), location=location
    )
    if reading.document is None:
        return CheckOutcome.could_not_run(definition, [problem])
    return CheckOutcome.failed(definition, [problem])
