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
