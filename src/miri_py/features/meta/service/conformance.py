"""Run a behavioural check family against a CLI (`miri conformance`).

The `cli` family's checks are the standard's contract for command-line
tools. Rules live in `policy/rules/cli/` and execute through the
framework's `cli.invoke` operator. Without a subject they judge this very
CLI, which miri.yaml wires in with its own `miri-cli.json`; with one
(`--subject`, J3 of the shared-layout plan) they judge any program, read
what to run from its `--describe`, and read what that can't say from the
`miri-cli.json` in the folder the run starts from, or the file named. A
check with no rule yet reports skipped with its weight forfeited, so
coverage is visible and never silently passed. `--profile core` runs and
counts only the checks the standard names Miri Core (J3).
"""

from __future__ import annotations

import dataclasses
import shutil
from collections.abc import Sequence
from enum import StrEnum
from pathlib import Path
from typing import Final

from miri_framework.cli.conformance import (
    AcceptedCodes,
    CodeSource,
    ConformanceProfile,
    ConformanceReport,
    build_report,
)
from miri_framework.cli.output import ErrorCode
from miri_framework.engine.runner import run_family_checks
from miri_framework.operators.cli_declarations import (
    DECLARATIONS_FILENAME,
    Declarations,
    DeclarationsError,
    load_declarations,
)
from miri_framework.operators.cli_subject import CliSubject, load_previous

from ....constants.errors import ExitCode
from ....core.service import ServiceError

ERROR_SUBJECT_FAMILY: Final[str] = (
    "--subject and --declarations judge the cli family only; the {family} "
    "family runs against miri's own servers until the MCP checks land (J5)"
)
ERROR_NO_PROGRAM: Final[str] = (
    "no program {program!r} to judge: it is not on PATH and is not a file"
)
ERROR_BAD_PREVIOUS: Final[str] = (
    "--previous must be the previous release's saved --describe JSON: {problem}"
)
ERROR_PROFILE_FAMILY: Final[str] = (
    "--profile core names the cli family's Core checks; the {family} family "
    "has no Core profile"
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
        return CliSubject(
            configured.argv, _declared(declarations), declared_in=declarations
        )
    program = argv[0]
    if shutil.which(program) is None and not Path(program).is_file():
        raise ServiceError(
            ErrorCode.VALIDATION,
            ERROR_NO_PROGRAM.format(program=program),
            exit_code=ExitCode.INVALID_USAGE,
        )
    path = declarations or Path.cwd() / DECLARATIONS_FILENAME
    return CliSubject(tuple(argv), _declared(path), declared_in=path)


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


def _given(judged: CliSubject, previous: Path | None, network: bool) -> CliSubject:
    """The subject, with what the run was given beyond the program itself.

    Args:
        judged: The subject.
        previous: The previous release's saved `--describe`, or None.
        network: Whether the judge may reach the network itself.

    Returns:
        The subject carrying both.

    Raises:
        ServiceError: VALIDATION when the previous release's file is not a
            usable `--describe` document.
    """
    reading = None
    if previous is not None:
        reading = load_previous(previous)
        if reading.problem:
            raise ServiceError(
                ErrorCode.VALIDATION,
                ERROR_BAD_PREVIOUS.format(problem=reading.problem),
                exit_code=ExitCode.INVALID_USAGE,
            )
    return dataclasses.replace(judged, previous=reading, network=network)


def _accepted(judged: CliSubject) -> AcceptedCodes:
    """The subject's own error codes, and where the run read them.

    Args:
        judged: The subject, after the run, so its `--describe` is read.

    Returns:
        The codes from a describe-v2 document, or else from the
        declarations file, with that file's path when it exists.
    """
    codes = judged.own_codes()
    if judged.describe().is_v2:
        return AcceptedCodes(codes=codes, source=CodeSource.DESCRIBE)
    path = judged.declared_in
    shown = str(path) if path is not None and path.is_file() else None
    return AcceptedCodes(codes=codes, source=CodeSource.DECLARATIONS, path=shown)


def run_conformance(
    family: DrivableFamily = DrivableFamily.CLI,
    subject: Sequence[str] = (),
    declarations: Path | None = None,
    previous: Path | None = None,
    network: bool = False,
    profile: ConformanceProfile = ConformanceProfile.FULL,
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
        previous: The previous release's saved `--describe` JSON. The
            checks that compare releases forfeit without it.
        network: Let the judge reach the network itself, to fetch what
            the subject's `--describe` points at. The subject's own
            network use doesn't depend on it.
        profile: Which checks to run and count: all of them, or the cli
            family's Core.

    Returns:
        The report `miri conformance --json` publishes.

    Raises:
        ServiceError: VALIDATION when the subject, its declarations or the
            previous release's file cannot be judged, or when a family
            other than cli is asked for its Core profile.
    """
    if profile is ConformanceProfile.CORE and family is not DrivableFamily.CLI:
        raise ServiceError(
            ErrorCode.VALIDATION,
            ERROR_PROFILE_FAMILY.format(family=family.value),
            exit_code=ExitCode.INVALID_USAGE,
        )
    judged = _given(
        _subject(family, subject, declarations) or CliSubject.configured(family.value),
        previous,
        network,
    )
    outcomes = run_family_checks(family.value, judged, only=profile.checks())
    accepted = _accepted(judged) if family is DrivableFamily.CLI else None
    return build_report(
        family.value,
        outcomes,
        subject=list(subject) or None,
        profile=profile,
        accepted=accepted,
    )
