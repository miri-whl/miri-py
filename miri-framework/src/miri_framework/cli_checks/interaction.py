"""Whether a command waits for input when nobody can give it any.

MIRI-CLI-006 runs commands with stdin closed, in an empty folder, behind
the network trap, as the run policy allows: bare when `--describe`
declares the command safe (all four marks false), else with the
`--dry-run` it declares, else not at all. A command whose entry declares
`uses_model: true` never starts, not even with `--dry-run`, since a run
may spend on a model; the owner decided so on December 26. A run still
going at the deadline is waiting for input, or hung, which an agent
can't tell apart.
The clause on a confirmation with no flag recorded in `--describe` needs
the confirmation found first, and is not judged.
"""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from typing import Final

from ..artifact import ArtifactContext
from ..engine.findings import CheckOutcome, SkipReason
from ..engine.models import CheckDefinition
from ..operators.cli import PARALLEL_RUNS
from ..operators.cli_subject import OBSERVE_TIMEOUT_SECONDS, Observed
from ..operators.described import DRY_RUN, Described, DescribedCommand
from .blocks import judged, unreadable
from .describe import LOCATION_DESCRIBE, subject_of

#: How long a run with stdin closed may take before it counts as waiting.
PROMPT_TIMEOUT_SECONDS: Final[float] = OBSERVE_TIMEOUT_SECONDS

WAITED: Final[str] = (
    "{argv}: with stdin closed, it had not finished after {seconds:g} s, so it "
    "is waiting for input or hung"
)
RAN: Final[str] = (
    "ran {count} commands with stdin closed in an empty folder, and none waited "
    "for input{rest}. A confirmation with no flag in --describe is not judged"
)
NOT_RUN: Final[str] = (
    "; not run, since --describe declares neither the command safe to run bare "
    "nor a --dry-run: {unrun}"
)
NOT_RUN_MODEL: Final[str] = (
    "; not run, since --describe declares that it calls a model: {unrun}"
)
UNDECLARED_MODEL: Final[str] = (
    "; --describe leaves model use undeclared for {ran}, which ran with " "--dry-run"
)


@dataclass(frozen=True)
class Planned:
    """The commands a run may start, and the ones it may not.

    Attributes:
        runs: The invocations, each the command path and maybe `--dry-run`.
        unrun: The commands the run policy leaves alone, by path.
        model: The commands left alone because their entry declares
            `uses_model: true`, by path.
        undeclared: The commands that run although their entry does not
            say whether they call a model (a describe-v1 entry), by path.
    """

    runs: tuple[tuple[str, ...], ...]
    unrun: tuple[str, ...]
    model: tuple[str, ...] = ()
    undeclared: tuple[str, ...] = ()

    def evidence(self) -> str:
        """What the run left alone, and what it ran without knowing.

        Returns:
            The clauses for the outcome's evidence, each led by `;`, or
            empty when every command ran as declared.
        """
        rest = ""
        if self.model:
            rest += NOT_RUN_MODEL.format(unrun=", ".join(self.model))
        if self.unrun:
            rest += NOT_RUN.format(unrun=", ".join(self.unrun))
        if self.undeclared:
            rest += UNDECLARED_MODEL.format(ran=", ".join(self.undeclared))
        return rest


def invocation(path: str, command: DescribedCommand) -> tuple[str, ...]:
    """How the run policy lets a command run with no input.

    Args:
        path: The command's path, space-separated.
        command: Its `--describe` entry.

    Returns:
        The argv: bare when declared safe, with `--dry-run` when it
        declares one, and empty when it may not run, which a command
        that declares `uses_model: true` never may.
    """
    if command.uses_model:
        return ()
    words = tuple(path.split())
    if command.declared_safe():
        return words
    if command.offers_dry_run():
        return (*words, DRY_RUN)
    return ()


def plan(document: Described) -> Planned:
    """Every command and subcommand, as the run policy lets it run.

    Args:
        document: The subject's `--describe`.

    Returns:
        What runs and what doesn't.
    """
    runs: list[tuple[str, ...]] = []
    unrun: list[str] = []
    model: list[str] = []
    undeclared: list[str] = []
    for path, command in document.every_command():
        argv = invocation(path, command)
        if command.uses_model:
            model.append(path)
            continue
        if not argv:
            unrun.append(path)
            continue
        runs.append(argv)
        if command.uses_model is None:
            undeclared.append(path)
    return Planned(tuple(runs), tuple(unrun), tuple(model), tuple(undeclared))


def check_non_interactive(
    context: ArtifactContext, definition: CheckDefinition
) -> CheckOutcome:
    """MIRI-CLI-006: no command blocks on a prompt when stdin is not a TTY.

    Each command the run policy allows runs with stdin closed, in an empty
    folder, behind the network trap. One still running after
    `PROMPT_TIMEOUT_SECONDS` fails the check. A command that declares it
    calls a model never runs: the evidence names it as not run, and it
    counts toward neither the pass nor the failure.

    Args:
        context: The subject, as the runner passes it.
        definition: The check.

    Returns:
        Failed with one violation per command that waited; skipped as
        comparison not possible when the run policy lets no command run;
        passed otherwise.
    """
    subject = subject_of(context)
    reading = subject.describe()
    if reading.document is None:
        return unreadable(definition, reading, LOCATION_DESCRIBE)
    planned = plan(reading.document)
    if not planned.runs:
        return CheckOutcome.skipped(definition, SkipReason.COMPARISON_NOT_POSSIBLE)
    seconds = PROMPT_TIMEOUT_SECONDS

    def watch(argv: tuple[str, ...]) -> Observed:
        """Run one command with nothing on stdin.

        Args:
            argv: The invocation.

        Returns:
            What it did.
        """
        return subject.observe(argv, timeout=seconds)

    with ThreadPoolExecutor(max_workers=PARALLEL_RUNS) as pool:
        observed = list(pool.map(watch, planned.runs))
    problems = [
        WAITED.format(argv=" ".join(run.argv), seconds=seconds)
        for run in observed
        if run.timed_out
    ]
    if problems:
        return judged(definition, problems, LOCATION_DESCRIBE)
    return CheckOutcome.passed(
        definition,
        evidence=RAN.format(count=len(planned.runs), rest=planned.evidence()),
    )
