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

from ..previous_release import discover_previous, previous_release_warning
from .models import BuildNote, NoteLevel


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
    from ...core.wheel_enhancer import enhance_wheel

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
    from ...core.wheel_enhancer import attest_wheel
    from ...linter.checks import get_registry
    from ...linter.checks.context import WheelContext
    from ...linter.checks.report import build_lint_report
    from ...linter.checks.runner import LinterCapabilities, run_checks
    from ...linter.checks.substance import measure_substance
    from ...linter.wheel_filename import WheelFilename

    registry = get_registry()
    failures: list[str] = []
    for wheel in wheels:
        prior = previous_releases or _prior_for(wheel)
        # Name what the comparison ran against: the four previous-release
        # checks are the difference between a real gate and four skips.
        if prior:
            notes.say(f"Comparing against {prior[0].name}")
            warning = previous_release_warning(wheel, prior[0])
            if warning:
                notes.say(warning, NoteLevel.WARNING)
        else:
            notes.say(
                "No previous release found beside this wheel — the four "
                "previous-release checks will skip.",
                NoteLevel.DETAIL,
            )
        outcomes = run_checks(
            wheel, registry, LinterCapabilities(), previous_wheel_paths=list(prior)
        )
        parsed = WheelFilename.of(wheel)
        report = build_lint_report(
            outcomes,
            registry,
            parsed.distribution if parsed else wheel.stem,
            parsed.version if parsed else "",
            substance=measure_substance(WheelContext(wheel)),
        )
        if attest:
            attest_wheel(wheel, report)
        failures.extend(
            f"{wheel.name}: {check_id}" for check_id in report.must_failures
        )
        notes.say(
            f"{wheel.name}: {report.scores.conformance}% of "
            f"{report.scores.effective_denominator}, {report.scores.grade}",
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
