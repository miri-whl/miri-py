"""Run a behavioural check family against a CLI (`miri conformance`).

The `cli` family's checks are the standard's contract for command-line
tools. Rules live in `policy/rules/cli/` and execute through the
framework's `cli.invoke` operator. Without a subject they judge this very
CLI, which miri.yaml wires in with its own `miri-cli.json`; with one
(`--subject`, J3 of the shared-layout plan) they judge any program, read
what to run from its `--describe`, and read what that can't say from the
`miri-cli.json` in the folder the run starts from, or the file named. A
check with no rule yet reports skipped with its weight forfeited, so
coverage is visible and never silently passed.
"""

from __future__ import annotations

import shutil
from collections.abc import Sequence
from enum import StrEnum
from pathlib import Path
from typing import Final

from miri_framework.cli.conformance import ConformanceReport, build_report
from miri_framework.cli.output import ErrorCode
from miri_framework.engine.runner import run_family_checks
from miri_framework.operators.cli_subject import (
    DECLARATIONS_FILENAME,
    CliSubject,
    Declarations,
    DeclarationsError,
    load_declarations,
)

from ....constants.errors import ExitCode
from ....core.service import ServiceError

ERROR_SUBJECT_FAMILY: Final[str] = (
    "--subject and --declarations judge the cli family only; the {family} "
    "family runs against miri's own servers until the MCP checks land (J5)"
)
ERROR_NO_PROGRAM: Final[str] = (
    "no program {program!r} to judge: it is not on PATH and is not a file"
)


class DrivableFamily(StrEnum):
    """The families this command can drive today."""

    CLI = "cli"
    SURFACE = "surface"
    CONSUMER = "consumer"


def _subject(
    family: DrivableFamily, argv: Sequence[str], declarations: Path | None
) -> CliSubject | None:
    """The program a run judges, when the caller named one.

    Args:
        family: The family to run.
        argv: The command that starts the program; empty for miri itself.
        declarations: Its declarations file; `miri-cli.json` in the
            current folder when None.

    Returns:
        The subject, or None for the configured one.

    Raises:
        ServiceError: VALIDATION when a subject or a declarations file is
            named for a family other than cli, when the program does not
            exist, or when its declarations file is not valid.
    """
    if not argv and declarations is None:
        return None
    if family is not DrivableFamily.CLI:
        raise ServiceError(
            ErrorCode.VALIDATION,
            ERROR_SUBJECT_FAMILY.format(family=family.value),
            exit_code=ExitCode.INVALID_USAGE,
        )
    if not argv and declarations is not None:
        configured = CliSubject.configured(family.value)
        return CliSubject(configured.argv, _declared(declarations))
    program = argv[0]
    if shutil.which(program) is None and not Path(program).is_file():
        raise ServiceError(
            ErrorCode.VALIDATION,
            ERROR_NO_PROGRAM.format(program=program),
            exit_code=ExitCode.INVALID_USAGE,
        )
    return CliSubject(
        tuple(argv), _declared(declarations or Path.cwd() / DECLARATIONS_FILENAME)
    )


def _declared(path: Path) -> Declarations:
    """Read a declarations file, as a service error when it is not valid.

    Args:
        path: The file.

    Returns:
        What it declares.

    Raises:
        ServiceError: VALIDATION naming what is wrong with it.
    """
    try:
        return load_declarations(path)
    except DeclarationsError as error:
        raise ServiceError(
            ErrorCode.VALIDATION, str(error), exit_code=ExitCode.INVALID_USAGE
        ) from error


def run_conformance(
    family: DrivableFamily = DrivableFamily.CLI,
    subject: Sequence[str] = (),
    declarations: Path | None = None,
) -> ConformanceReport:
    """Run one check family against a CLI.

    A failed check is a result, not an error: the report carries it, and
    the CLI decides what exit status that earns.

    Args:
        family: Which behavioural check family to run.
        subject: The command that starts the program to judge; empty
            for this CLI.
        declarations: The program's declarations file, when not the
            default.

    Returns:
        The report `miri conformance --json` publishes.

    Raises:
        ServiceError: VALIDATION when the subject or its declarations
            cannot be judged.
    """
    judged = _subject(family, subject, declarations)
    return build_report(
        family.value,
        run_family_checks(family.value, judged),
        subject=list(subject) or None,
    )
