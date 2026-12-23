"""Rules that read the subject's `--describe` document, and nothing else."""

from __future__ import annotations

from collections.abc import Iterator
from typing import Final

from ..artifact import ArtifactContext
from ..engine.findings import CheckOutcome, Violation
from ..engine.models import CheckDefinition
from ..json_types import JsonValue
from ..operators.cli_subject import SCHEMA_VERSION_KEY, CliSubject

FIELD_COMMANDS: Final[str] = "commands"
FIELD_SUBCOMMANDS: Final[str] = "subcommands"
FIELD_NAME: Final[str] = "name"
FIELD_USES_MODEL: Final[str] = "uses_model"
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


def every_command(
    entries: JsonValue, parents: tuple[str, ...] = ()
) -> Iterator[tuple[str, dict]]:
    """Each command and subcommand in a `--describe` command list.

    Args:
        entries: A `commands` or `subcommands` array.
        parents: The names above this level.

    Yields:
        The command's full path, space-separated, and its entry.
    """
    if not isinstance(entries, list):
        return
    for entry in entries:
        if not isinstance(entry, dict):
            continue
        name = entry.get(FIELD_NAME)
        if not isinstance(name, str):
            continue
        path = (*parents, name)
        yield " ".join(path), entry
        yield from every_command(entry.get(FIELD_SUBCOMMANDS), path)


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
    if reading.document is None:
        return CheckOutcome.failed(
            definition,
            [
                Violation.for_check(
                    definition, reading.problem, location=LOCATION_DESCRIBE
                )
            ],
        )
    if not reading.is_v2:
        version = reading.document.get(SCHEMA_VERSION_KEY)
        return CheckOutcome.excluded(definition, NOT_V2.format(version=version))
    violations = [
        Violation.for_check(
            definition, NO_DECLARATION.format(command=path), location=path
        )
        for path, entry in every_command(reading.document.get(FIELD_COMMANDS))
        if not isinstance(entry.get(FIELD_USES_MODEL), bool)
    ]
    if violations:
        return CheckOutcome.failed(definition, violations)
    return CheckOutcome.passed(definition)
