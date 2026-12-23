"""Rules that read the subject's `--describe` document, and nothing else."""

from __future__ import annotations

from typing import Final

from ..artifact import ArtifactContext
from ..engine.findings import CheckOutcome, Violation
from ..engine.models import CheckDefinition
from ..operators.cli_subject import CliSubject

LOCATION_DESCRIBE: Final[str] = "--describe"

NOT_V2: Final[str] = (
    "the subject's --describe is not describe-v2 (schema_version {version!r}), "
    "and v1 has no field to carry uses_model"
)
NO_DECLARATION: Final[str] = (
    "{command}: no uses_model, which can't be told apart from a tool that never "
    "considered the question; declare true or false"
)


def subject_of(context: ArtifactContext) -> CliSubject:
    """The subject a native cli rule judges.

    A behavioural run hands every rule its subject. A rule run on its own
    with any other context judges the family's configured one, as
    `cli.invoke` does.

    Args:
        context: What the runner passed.

    Returns:
        The subject.
    """
    if isinstance(context, CliSubject):
        return context
    return CliSubject.configured("cli")


def check_model_use_declared(
    context: ArtifactContext, definition: CheckDefinition
) -> CheckOutcome:
    """MIRI-CLIX-001: every command says whether running it calls a model.

    Conditional on describe-v2: a v1 document has no field for the
    declaration, so the check is excluded with that reason. On v2, each
    command and subcommand must carry `uses_model`, true or false. The
    observational clause (a command declaring false that calls a model
    provider when run) needs a fixture run and is not judged here.

    Args:
        context: The subject, as the runner passes it.
        definition: The check.

    Returns:
        Excluded for v1; failed with one violation per undeclared
        command; passed otherwise. An unusable `--describe` fails, as it
        does for every rule that reads it.
    """
    reading = subject_of(context).describe()
    document = reading.document
    if document is None:
        return CheckOutcome.failed(
            definition,
            [
                Violation.for_check(
                    definition, reading.problem, location=LOCATION_DESCRIBE
                )
            ],
        )
    if not document.is_v2:
        version = document.written("schema_version")
        return CheckOutcome.excluded(definition, NOT_V2.format(version=version))
    violations = [
        Violation.for_check(
            definition, NO_DECLARATION.format(command=path), location=path
        )
        for path, command in document.every_command()
        if command.uses_model is None
    ]
    if violations:
        return CheckOutcome.failed(definition, violations)
    return CheckOutcome.passed(definition)
