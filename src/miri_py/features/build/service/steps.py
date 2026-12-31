"""Post-build wheel steps: dist-info enhancement and attestation.

Both open a finished wheel and write into its dist-info, both are
optional, and both fail soft: a built artifact is worth more than an
enhancement that did not land. They report what a person should know as
notes rather than printing it, so the CLI and an MCP tool can both show
them.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Final

from ...score import discover_previous, ships_agent_metadata
from .models import BuildNote, NoteLevel

NOTE_NO_METADATA: Final[str] = (
    "{wheel} has no agent-metadata/ inside its package, so an agent that "
    "installs it finds none. The project's build backend left the folder "
    "out: declare agent-metadata/ as package data in pyproject.toml and "
    "build again. `miri score` on this wheel shows the setting."
)


@dataclass
class StepNotes:
    """The notes a run collects, in order.

    Attributes:
        notes: What has been said so far.
    """

    notes: list[BuildNote] = field(default_factory=list)

    def say(self, text: str, level: NoteLevel = NoteLevel.INFO) -> None:
        """Record one note.

        Args:
            text: What to say.
            level: How loudly.
        """
        self.notes.append(BuildNote(text=text, level=level))


def warn_without_metadata(wheels: list[Path], notes: StepNotes) -> None:
    """Name each wheel the backend built without its agent metadata.

    A warning and not a failure: a project may build before it has adopted
    the standard, and `--verify` is what refuses the wheel.

    Args:
        wheels: The wheels built.
        notes: Where to say it.
    """
    for wheel in wheels:
        if not ships_agent_metadata(wheel):
            notes.say(NOTE_NO_METADATA.format(wheel=wheel.name), NoteLevel.WARNING)


def enhance_dist_info(wheels: list[Path], notes: StepNotes) -> bool:
    """Inject AGENT_EXAMPLES.json into each wheel's dist-info.

    A failure here downgrades rather than aborts: the wheel is valid
    without the injection, and losing a built artifact over an optional
    enhancement is the worse trade.

    Args:
        wheels: The wheels to enhance.
        notes: Where to say why it was skipped.

    Returns:
        Whether every wheel was enhanced.
    """
    from ..engine import enhance_wheel

    try:
        for wheel in wheels:
            enhance_wheel(wheel)
    except Exception as error:  # Fail soft: a corrupt zip raises BadZipFile.
        notes.say(f"Enhancement warning: {error}", NoteLevel.DETAIL)
        return False
    return True


def attest_wheels(
    wheels: list[Path],
    notes: StepNotes,
    previous_releases: tuple[Path, ...] = (),
    attest: bool = True,
) -> list[str]:
    """Score each built wheel and, when asked, inject its conformance receipt.

    Runs after dist-info enhancement, because the receipt binds to
    everything the wheel ships, AGENT_EXAMPLES.json included. The receipt
    is self-issued and says so; it is evidence that the publisher ran the
    linter over exactly these bytes, never evidence that the result is
    favourable.

    Handing the pass a previous release wakes the four freshness checks
    (no silent removals, changelog validity, uncovered delta, dangling
    claim), which report `previous_release_unavailable` without one.

    Args:
        wheels: The wheels to score.
        notes: Where to say what each was compared against.
        previous_releases: Prior wheels, newest first.
        attest: Whether to write the receipt. False still scores, which
            is what `--verify` alone asks for.

    Returns:
        Every MUST that failed, across all wheels, as "wheel: CHECK-ID".
        The caller decides whether that ends the build.
    """
    from ...score import score_wheel
    from ..engine import attest_wheel

    failures: list[str] = []
    for wheel in wheels:
        prior = previous_releases or _prior_for(wheel)
        # Name what the comparison ran against: the four previous-release
        # checks are the difference between a real gate and four skips.
        if prior:
            notes.say(f"Comparing against {prior[0].name}")
        else:
            notes.say(
                "No previous release found beside this wheel — the four "
                "previous-release checks will skip.",
                NoteLevel.DETAIL,
            )
        # The same run `miri score` makes, so the receipt a wheel carries
        # says what `miri score` says about it: the artefact named from
        # METADATA, the run record, the document conditions.
        report = score_wheel(wheel, previous_releases=prior).report
        for warning in report.warnings or ():
            notes.say(warning, NoteLevel.WARNING)
        if attest:
            attest_wheel(wheel, report)
        failures.extend(
            f"{wheel.name}: {check_id}" for check_id in report.must_failures
        )
        withheld = report.scores.conformance_detail.gold_note()
        notes.say(
            f"{wheel.name}: {report.scores.conformance}% of "
            f"{report.scores.effective_denominator}, {report.scores.grade}"
            + (f" ({withheld})" if withheld else ""),
            NoteLevel.DETAIL,
        )
    return failures


def _prior_for(wheel: Path) -> tuple[Path, ...]:
    """The previous release sitting beside this one, if there is one.

    Args:
        wheel: The wheel just built.

    Returns:
        A one-wheel tuple, or empty when this is the first release in its
        output directory.
    """
    found = discover_previous(wheel, wheel.parent)
    return () if found is None else (found,)
