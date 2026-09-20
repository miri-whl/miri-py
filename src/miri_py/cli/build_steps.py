"""Post-build wheel steps: dist-info enhancement and attestation.

Both open a finished wheel and write into its dist-info, both are
optional, and both must fail soft — a built artifact is worth more than
an enhancement that did not land. Split out of `build` when that file
crossed the size cap; the command decides what to run, these decide
what gets written into the archive.
"""

from __future__ import annotations

from pathlib import Path

from rich.console import Console
from rich.progress import Progress


def enhance_dist_info(
    wheels: list[Path], progress: Progress, console: Console, verbose: bool
) -> None:
    """Inject AGENT_EXAMPLES.json into each wheel's dist-info.

    A failure here downgrades rather than aborts: the wheel is valid
    without the injection, and losing a built artifact over an optional
    enhancement is the worse trade.

    Args:
        wheels: The wheels to enhance.
        progress: The progress display.
        console: Where to warn.
        verbose: Whether to give the reason.
    """
    task = progress.add_task("🧬 Enhancing wheel dist-info...", total=None)
    try:
        from ..core.wheel_enhancer import enhance_wheel

        for wheel in wheels:
            enhance_wheel(wheel)
        progress.update(task, description="✅ Dist-info enhanced")
    except Exception as error:
        progress.update(task, description="⚠️ Dist-info enhancement skipped")
        if verbose:
            console.print(f"[yellow]Enhancement warning: {error}[/yellow]")


def attest_wheels(
    wheels: list[Path], progress: Progress, console: Console, verbose: bool
) -> None:
    """Score each built wheel and inject its conformance receipt.

    Runs after dist-info enhancement, because the receipt binds to
    everything the wheel ships — including AGENT_EXAMPLES.json. Scoring
    costs a full lint pass, which is why this is opt-in behind
    --attest rather than part of every build.

    The receipt is self-issued and says so; it is evidence that the
    publisher ran the linter over exactly these bytes, never evidence
    that the result is favourable or honest. A consumer verifies the
    binding cheaply and re-lints when the answer matters.

    Args:
        wheels: The wheels to attest.
        progress: The progress display.
        console: Where to warn.
        verbose: Whether to give the reason.
    """
    task = progress.add_task("🧾 Scoring and attesting...", total=None)
    try:
        from ..core.wheel_enhancer import attest_wheel
        from ..linter.checks import get_registry
        from ..linter.checks.context import WheelContext
        from ..linter.checks.report import build_lint_report
        from ..linter.checks.runner import LinterCapabilities, run_checks
        from ..linter.checks.substance import measure_substance
        from ..linter.wheel_filename import WheelFilename

        registry = get_registry()
        for wheel in wheels:
            outcomes = run_checks(wheel, registry, LinterCapabilities())
            parsed = WheelFilename.of(wheel)
            report = build_lint_report(
                outcomes,
                registry,
                parsed.distribution if parsed else wheel.stem,
                parsed.version if parsed else "",
                substance=measure_substance(WheelContext(wheel)),
            )
            attest_wheel(wheel, report)
            if verbose:
                console.print(
                    f"[dim]{wheel.name}: {report.scores.conformance}% of "
                    f"{report.scores.effective_denominator}, "
                    f"{report.scores.grade}[/dim]"
                )
        progress.update(task, description="✅ Conformance receipt written")
    except Exception as error:
        progress.update(task, description="⚠️ Attestation skipped")
        if verbose:
            console.print(f"[yellow]Attestation warning: {error}[/yellow]")
