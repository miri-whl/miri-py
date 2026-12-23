"""Whether a deprecated surface warns on stderr and leaves stdout to the payload.

MIRI-CLI-034 runs each surface `--describe` marks deprecated with `--json`.
The judge can't supply positional arguments, which `--describe` doesn't
list, so a surface that needs one may stop at a usage error before its
warning code runs. Such a run says nothing about the warning, and the
owner decided for J4 that it is not judged. The standard is asked for a
way to name a safe invocation (`standards-contribution/cli-034-invocation.md`).
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from typing import Final

from ..artifact import ArtifactContext
from ..engine.findings import CheckOutcome, SkipReason
from ..engine.models import CheckDefinition
from ..operators.cli_subject import CliSubject, Observed
from .blocks import fail
from .describe import FIELD_COMMANDS, LOCATION_DESCRIBE, subject_of
from .lifecycle import JSON_FLAG
from .surfaces import DRY_RUN, Marked, command_entries, deprecated_surfaces

#: A deprecation notice, in any case.
DEPRECATION_TEXT: Final[re.Pattern[str]] = re.compile(r"deprecat", re.IGNORECASE)

NO_DEPRECATED_BLOCK: Final[str] = "no lifecycle block in --describe says deprecated"
NOT_ONE_DOCUMENT: Final[str] = (
    "{argv}: stdout is not one JSON document, so a caller's parse fails on the "
    "deprecated surface"
)
WARNED_ON_STDOUT: Final[str] = "{argv}: the deprecation warning is on stdout: {line!r}"
WARNED_NOWHERE: Final[str] = (
    "{argv}: exited 0 and warned on neither stdout nor stderr that {surface} is "
    "deprecated"
)
JUDGED: Final[str] = (
    "ran {judged} in an empty folder; each warned on stderr and kept stdout to "
    "one JSON document{rest}"
)
NOT_REACHED: Final[str] = (
    "; not judged, since each exited non-zero without a warning, which a usage "
    "error before the surface ran also does: {unreached}"
)
NOT_RUN: Final[str] = (
    "; not run, since --describe declares neither the command and flag safe "
    "to run bare nor a --dry-run: {unrun}"
)


@dataclass(frozen=True)
class RunPlan:
    """How a deprecated surface is run, if it may be.

    Attributes:
        surface: The surface.
        argv: The invocation; empty when the run policy allows none.
    """

    surface: Marked
    argv: tuple[str, ...] = ()


def plan(surface: Marked) -> RunPlan:
    """The invocation the run policy allows for a deprecated surface.

    Bare (with `--json`) when the command is declared safe and the flag
    changes nothing about that; else with `--dry-run` when the command
    declares one; else not at all.

    Args:
        surface: The surface.

    Returns:
        Its plan.
    """
    bare = surface.command.declared_safe() and (
        surface.flag is None or surface.flag.leaves_alone()
    )
    if bare:
        return RunPlan(surface, (*surface.words, JSON_FLAG))
    if surface.command.offers_dry_run():
        return RunPlan(surface, (*surface.words, DRY_RUN, JSON_FLAG))
    return RunPlan(surface)


def _one_document(text: str) -> bool:
    """Whether text is exactly one JSON document.

    Args:
        text: What the run printed on stdout.

    Returns:
        True when it parses whole.
    """
    try:
        json.loads(text)
    except ValueError:
        return False
    return True


def verdict(surface: Marked, observed: Observed) -> list[str] | None:
    """What one run of a deprecated surface shows.

    Args:
        surface: The surface.
        observed: Its run.

    Returns:
        The problems (empty when it warned on stderr and kept stdout to one
        document); None when the run did not reach the surface, which is
        a run that did not finish, or one that exited non-zero with no
        warning anywhere.
    """
    ran = observed.ran
    if ran is None:
        return None
    warned = bool(DEPRECATION_TEXT.search(ran.stderr))
    on_stdout = [
        line
        for line in ran.stdout.splitlines()
        if DEPRECATION_TEXT.search(line) and surface.entry.name in line
    ]
    said = " ".join(observed.argv)
    if not warned and not on_stdout:
        if ran.returncode != 0:
            return None
        return [WARNED_NOWHERE.format(argv=said, surface=surface.said)]
    problems: list[str] = []
    if not _one_document(ran.stdout):
        problems.append(NOT_ONE_DOCUMENT.format(argv=said))
    problems.extend(WARNED_ON_STDOUT.format(argv=said, line=line) for line in on_stdout)
    return problems


def _deprecated(subject: CliSubject) -> list[Marked] | str:
    """The surfaces `--describe` marks deprecated, or why it gave none.

    Args:
        subject: The CLI.

    Returns:
        The surfaces, or the problem.
    """
    reading = subject.describe()
    if reading.document is None:
        return reading.problem
    return deprecated_surfaces(command_entries(reading.document.get(FIELD_COMMANDS)))


def check_warnings_on_stderr(
    context: ArtifactContext, definition: CheckDefinition
) -> CheckOutcome:
    """MIRI-CLI-034: a deprecated surface warns, on stderr, and stdout stays clean.

    Each surface `--describe` marks deprecated runs as `plan` allows, with
    stdin closed, in an empty folder, behind the network trap. A run fails
    when stdout isn't one JSON document, when the warning is on stdout, or
    when it exits 0 and warns nowhere. A run that exits non-zero without a
    warning didn't reach the surface and is not judged.

    Args:
        context: The subject, as the runner passes it.
        definition: The check.

    Returns:
        Excluded when nothing is deprecated; failed when a run fails;
        passed when one run was judged and none failed; skipped as
        comparison not possible when no run could be judged.
    """
    subject = subject_of(context)
    surfaces = _deprecated(subject)
    if isinstance(surfaces, str):
        return fail(definition, [surfaces], LOCATION_DESCRIBE)
    if not surfaces:
        return CheckOutcome.excluded(definition, NO_DEPRECATED_BLOCK)
    problems: list[str] = []
    judged: list[str] = []
    unreached: list[str] = []
    unrun: list[str] = []
    for planned in map(plan, surfaces):
        if not planned.argv:
            unrun.append(planned.surface.said)
            continue
        found = verdict(planned.surface, subject.observe(planned.argv))
        said = " ".join(planned.argv)
        if found is None:
            unreached.append(said)
            continue
        judged.append(said)
        problems.extend(found)
    if problems:
        return fail(definition, problems, LOCATION_DESCRIBE)
    if not judged:
        return CheckOutcome.skipped(definition, SkipReason.COMPARISON_NOT_POSSIBLE)
    rest = (NOT_REACHED.format(unreached=", ".join(unreached)) if unreached else "") + (
        NOT_RUN.format(unrun=", ".join(unrun)) if unrun else ""
    )
    return CheckOutcome.passed(
        definition, evidence=JUDGED.format(judged=", ".join(judged), rest=rest)
    )
