"""Finding the release a new wheel should be measured against.

Four MUST checks — no silent removals, changelog validity, uncovered
delta, dangling claim — exist to catch the release that changed
something and never said so. All four have sat dark since they were
written, reporting `previous_release_unavailable` on every run, because
nothing ever handed them a prior wheel to compare against. A check that
never executes is indistinguishable from a check that does not exist.

The prior wheel is usually already on disk: a project builds into the
same output directory release after release, so `dist/` holds its own
history. This picks the highest version strictly below the one being
built, which is what "the release before this one" means, and reports
its choice rather than making it silently — comparing against the wrong
wheel would produce a confident answer to a question nobody asked.
"""

from __future__ import annotations

from pathlib import Path

from packaging.version import InvalidVersion, Version
from rich.console import Console

from miri_framework.naming import normalize_name

from ..linter.wheel_filename import WheelFilename


def discover_previous(current: Path, search: Path) -> Path | None:
    """The newest wheel in `search` older than `current`.

    Args:
        current: The wheel just built.
        search: Where previous releases accumulate, usually the output
            directory.

    Returns:
        The closest prior release of the same distribution, or None
        when the directory holds no older build — which is the honest
        answer for a first release and leaves the checks skipped rather
        than inventing a comparison.
    """
    parsed = WheelFilename.of(current)
    if parsed is None:
        return None
    try:
        current_version = Version(parsed.version)
    except InvalidVersion:
        return None
    distribution = normalize_name(parsed.distribution)

    candidates: list[tuple[Version, Path]] = []
    for candidate in search.glob("*.whl"):
        if candidate.resolve() == current.resolve():
            continue
        other = WheelFilename.of(candidate)
        if other is None or normalize_name(other.distribution) != distribution:
            continue
        try:
            version = Version(other.version)
        except InvalidVersion:
            continue
        if version >= current_version:
            continue
        candidates.append((version, candidate))

    if not candidates:
        return None
    return max(candidates, key=lambda item: item[0])[1]


def warn_unless_older(wheel: Path, prior: Path, console: Console) -> None:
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
    message = previous_release_warning(wheel, prior)
    if message:
        console.print(f"[yellow]⚠️ {message}[/yellow]")


def previous_release_warning(wheel: Path, prior: Path) -> str:
    """The same warning as plain text, for the machine channel.

    Split from the console path so both say the same thing. A reporter
    gating CI asked for this in the JSON report rather than only on
    stderr, because a gate script that cannot see a warning behaves as
    though there is none (miri-py #51, third round).

    Args:
        wheel: The wheel being scored or built.
        prior: What was handed in as its predecessor.

    Returns:
        The warning, or "" when the previous release really is older
        (or either filename does not parse as a wheel).
    """
    from ..linter.checks import get_registry
    from ..linter.checks.models import Requirement

    current = WheelFilename.parse(wheel.name)
    earlier = WheelFilename.parse(prior.name)
    if current is None or earlier is None:
        return ""
    try:
        if Version(earlier.version) < Version(current.version):
            return ""
    except InvalidVersion:
        return ""
    relation = (
        "the same version as" if earlier.version == current.version else ("newer than")
    )
    # The affected checks are read from the registry, not spelled here.
    # Naming them in a literal couples this message to the committee's
    # vocabulary and goes stale the moment the requirement moves, which
    # is why `src` carries a zero ceiling for check-id literals. It is
    # also more accurate: four checks declare `previous-release`, and
    # the first draft of this line named two.
    affected = sorted(
        check.id
        for check in get_registry().active()
        if Requirement.PREVIOUS_RELEASE in check.requirements
    )
    return (
        f"{prior.name} is {relation} {wheel.name} ({current.version}). "
        f"The measured delta is not a release delta, so "
        f"{', '.join(affected)} will report no change."
    )
