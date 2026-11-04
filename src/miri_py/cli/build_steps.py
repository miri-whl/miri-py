"""Post-build wheel steps: dist-info enhancement and attestation.

Both open a finished wheel and write into its dist-info, both are
optional, and both must fail soft — a built artifact is worth more than
an enhancement that did not land. Split out of `build` when that file
crossed the size cap; the command decides what to run, these decide
what gets written into the archive.
"""

from __future__ import annotations

from pathlib import Path

from packaging.version import InvalidVersion, Version
from rich.console import Console
from rich.progress import Progress

from miri_framework.engine.models import Requirement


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
    wheels: list[Path],
    progress: Progress,
    console: Console,
    verbose: bool,
    previous_releases: tuple[Path, ...] = (),
    attest: bool = True,
) -> list[str]:
    """Score each built wheel and inject its conformance receipt.

    Runs after dist-info enhancement, because the receipt binds to
    everything the wheel ships — including AGENT_EXAMPLES.json. Scoring
    costs a full lint pass, which is why this is opt-in behind
    --attest rather than part of every build.

    The receipt is self-issued and says so; it is evidence that the
    publisher ran the linter over exactly these bytes, never evidence
    that the result is favourable or honest. A consumer verifies the
    binding cheaply and re-lints when the answer matters.

    Handing the pass a previous release is what wakes the four
    freshness checks — no silent removals, changelog validity,
    uncovered delta, dangling claim. They are the ones that catch a
    release which changed something and never said so, and they report
    `previous_release_unavailable` until somebody gives them a prior
    wheel to compare against.

    Args:
        wheels: The wheels to attest.
        progress: The progress display.
        console: Where to warn.
        verbose: Whether to give the reason.
        previous_releases: Prior wheels, newest first, for the
            freshness checks.
        attest: Whether to write the receipt. False still scores, which
            is what `--verify` alone asks for.

    Returns:
        Every MUST that failed, across all wheels, as
        "wheel: CHECK-ID" — empty when nothing failed. The caller
        decides whether that ends the build.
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
        failures: list[str] = []
        for wheel in wheels:
            prior = previous_releases or _prior_for(wheel, console, verbose)
            # Name what the comparison ran against. The four
            # previous-release checks are the difference between a real
            # gate and four `previous_release_unavailable` skips, and
            # without this line a maintainer cannot tell which they got
            # — the gate guide already claims this is reported.
            if prior:
                console.print(f"[dim]Comparing against {prior[0].name}[/dim]")
                _warn_unless_older(wheel, prior[0], console)
            elif verbose:
                console.print(
                    "[yellow]No previous release found beside this wheel — "
                    "the four previous-release checks will skip.[/yellow]"
                )
            outcomes = run_checks(
                wheel,
                registry,
                LinterCapabilities(),
                previous_wheel_paths=list(prior),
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
            if verbose:
                console.print(
                    f"[dim]{wheel.name}: {report.scores.conformance}% of "
                    f"{report.scores.effective_denominator}, "
                    f"{report.scores.grade}[/dim]"
                )
        # The tick is earned, not assumed. This said "✅ Wheel verified"
        # before returning the failures it had just computed, so every
        # failing run printed a tick and then the verdict underneath it
        # — 8 of 8 runs in one reporter's matrix. The exit code was
        # right and the log read as a pass (miri-py #48 item 2).
        if failures:
            progress.update(
                task,
                description=(
                    f"❌ {len(failures)} MUST check(s) failed"
                    if attest
                    else "❌ Wheel not verified"
                ),
            )
            return failures
        progress.update(
            task,
            description=(
                "✅ Conformance receipt written" if attest else "✅ Wheel verified"
            ),
        )
        return failures
    except Exception as error:
        progress.update(task, description="⚠️ Attestation skipped")
        if verbose:
            console.print(f"[yellow]Attestation warning: {error}[/yellow]")
        return []


def _warn_unless_older(wheel: Path, prior: Path, console: Console) -> None:
    """Say so when the "previous" release is not actually earlier.

    `--previous-release` was taken at its word. A reporter passed the
    published 0.11.8 wheel as the previous release of a 0.11.8 build,
    and the run printed "Comparing against ..." and went ahead without
    a word (miri-py #51). A delta measured against itself is empty, so
    MIRI-PY-030 and 043 report that nothing changed — which is true of
    the comparison and says nothing about the release.

    A warning rather than a refusal. The caller may be re-scoring a
    published artifact deliberately, and a build that stops because two
    version strings match would be worse than one that says what it is
    doing. The checks' own verdicts are unaffected.

    Args:
        wheel: The wheel being built.
        prior: What was handed in as its predecessor.
        console: Where to warn.
    """
    from ..linter.wheel_filename import WheelFilename

    current = WheelFilename.parse(wheel.name)
    earlier = WheelFilename.parse(prior.name)
    if current is None or earlier is None:
        return
    try:
        if Version(earlier.version) < Version(current.version):
            return
    except InvalidVersion:
        return
    relation = (
        "the same version as" if earlier.version == current.version else ("newer than")
    )
    # The affected checks are read from the registry, not spelled here.
    # Naming them in a literal couples this message to the committee's
    # vocabulary and goes stale the moment the requirement moves, which
    # is why `src` carries a zero ceiling for check-id literals. It is
    # also more accurate: four checks declare `previous-release`, and
    # the first draft of this line named two.
    from ..linter.checks import get_registry

    affected = sorted(
        check.id
        for check in get_registry().active()
        if Requirement.PREVIOUS_RELEASE in check.requirements
    )
    console.print(
        f"[yellow]⚠️ {prior.name} is {relation} this build "
        f"({current.version}). The measured delta is not a release delta, "
        f"so {', '.join(affected)} will report no change.[/yellow]"
    )


def _prior_for(wheel: Path, console: Console, verbose: bool) -> tuple[Path, ...]:
    """The previous release sitting beside this one, if there is one.

    Args:
        wheel: The wheel just built.
        console: Where to name the choice.
        verbose: Whether to say what was picked.

    Returns:
        A one-wheel tuple, or empty when this is the first release in
        its output directory. Never silent: comparing against the wrong
        wheel gives a confident answer to a question nobody asked, so
        the choice is printed.
    """
    from .previous_release import discover_previous

    found = discover_previous(wheel, wheel.parent)
    if found is None:
        return ()
    if verbose:
        console.print(f"[dim]comparing against {found.name}[/dim]")
    return (found,)
