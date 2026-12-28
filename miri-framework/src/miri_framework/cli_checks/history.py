"""Whether the changelog and the removals agree with the release before.

Four checks compare the current `--describe` with the previous release's
(`--previous FILE`), and the runner forfeits them without it. 030 asks
that `changelog --since <previous>` name what moved: each surface added,
removed or newly deprecated, and a `schema_version` bump, in a release
shape that carries all five of the standard's categories. 035 asks that a
removed surface was deprecated in a release where it still worked, at
least one minor release earlier. 036 asks that each deprecation appear in
the changelog entry of the release that made it. 037 asks that nothing
was removed without a deprecation first. An exit code whose meaning
changed can't be seen in `--describe`, so that clause of 030 is not
judged.
"""

from __future__ import annotations

from collections.abc import Sequence
from typing import Final

from ..artifact import ArtifactContext
from ..engine.findings import CheckOutcome, SkipReason
from ..engine.models import CheckDefinition
from ..operators.cli_subject import CliSubject, outermost
from ..operators.described import Described, Surface
from .blocks import judged, unreadable
from .changelog import (
    CHANGELOG,
    HISTORY_ARGV,
    LOCATION_CHANGELOG,
    Changelog,
    ChangelogRelease,
    ordered,
    read_changelog,
    release_versions,
)
from .describe import LOCATION_DESCRIBE, subject_of
from .lifecycle import JSON_FLAG
from .surfaces import FLAG_PREFIX, Marked, deprecated_surfaces, every_surface

SINCE_FLAG: Final[str] = "--since"
FIELD_ADDED: Final[str] = "added"
FIELD_REMOVED: Final[str] = "removed"
FIELD_DEPRECATED: Final[str] = "deprecated"
FIELD_SCHEMA_CHANGE: Final[str] = "schema_version_change"
#: The five categories §5.2 makes normative, as a release entry spells them.
CATEGORIES: Final[tuple[str, ...]] = (
    FIELD_ADDED,
    FIELD_REMOVED,
    FIELD_DEPRECATED,
    FIELD_SCHEMA_CHANGE,
    "exit_code_changes",
)
#: What may wrap a surface's name in an entry written in words.
WRAPPING: Final[str] = "`'\".,;:()[]"

NO_PREVIOUS: Final[str] = (
    "the previous release's --describe names no identity.version, so there "
    "is no release to ask changelog --since for"
)
NO_ANSWER: Final[str] = (
    "changelog --since {since} --json printed no JSON document with a releases " "array"
)
NO_CATEGORY: Final[str] = (
    "changelog --since {since} --json: no release entry carries {category}, one "
    "of the five categories the standard makes normative"
)
UNNAMED: Final[str] = (
    "{surface}: {how} since {since}, and no entry of changelog --since {since} "
    "--json names it under {category}"
)
UNSTATED_SCHEMA: Final[str] = (
    "--describe's schema_version moved from {before} to {after} since {since}, "
    "and no release in changelog --since {since} --json gives a "
    "schema_version_change"
)
COVERED: Final[str] = (
    "diffed --describe against {since}'s: {added} added, {removed} removed and "
    "{deprecated} newly deprecated surfaces, each named in changelog --since "
    "{since}{schema}; exit-code meaning changes are not judged, since "
    "--describe doesn't carry them"
)
SCHEMA_NOTED: Final[str] = ", and the schema_version bump stated"
NOTHING_REMOVED: Final[str] = (
    "every surface the previous release's --describe declares is still declared"
)
NEVER_DEPRECATED: Final[str] = (
    "{surface}: removed since {since}, whose --describe didn't mark it "
    "deprecated, so no release warned while it still worked"
)
INSIDE_ONE_MINOR: Final[str] = (
    "{surface}: deprecated since {deprecated} and gone by {current}, inside one "
    "minor series"
)
SHORT_RUNWAY: Final[str] = (
    "{surface}: removed_in {removed_in} is in the same minor series as "
    "deprecated_since {deprecated}"
)
ONE_ENTRY: Final[str] = (
    "{version}: changelog --since {since} lists {surface} as deprecated and "
    "removed in the same release"
)
GRACE_HELD: Final[str] = (
    "{count} surfaces removed since {since}, each deprecated in it and at "
    "least one minor release earlier"
)
SILENT: Final[str] = (
    "{surface}: removed since {since}, and neither that release's --describe "
    "nor an earlier changelog entry marks it deprecated"
)
UNANNOUNCED: Final[str] = (
    "{version}: changelog --since {since} lists {entry!r} as removed, and no "
    "earlier release lists it as deprecated"
)
ANNOUNCED: Final[str] = "{count} surfaces removed since {since}, each deprecated first"
NO_SINCE_FIELD: Final[str] = "no deprecated surface carries lifecycle.deprecated_since"
NO_HISTORY: Final[str] = "changelog --json printed no release history"
NO_ENTRY: Final[str] = (
    "{surface}: deprecated since {deprecated}, and changelog --since {asked} "
    "--json has no entry for {deprecated}"
)
NOT_LISTED: Final[str] = (
    "{surface}: deprecated since {deprecated}, and the {deprecated} entry of "
    "changelog --since {asked} --json doesn't list it as deprecated"
)
COHERENT: Final[str] = (
    "each of {count} deprecated surfaces is listed as deprecated by the release "
    "its deprecated_since names"
)


def since_argv(version: str) -> tuple[str, ...]:
    """The invocation that asks what moved after a release.

    Args:
        version: The release.

    Returns:
        `changelog --since <version> --json`.
    """
    return (CHANGELOG, SINCE_FLAG, version, JSON_FLAG)


def names(entry: str, surface: Sequence[str]) -> bool:
    """Whether a changelog entry names a surface.

    An entry names it when the surface's words appear in it in order,
    quoting and punctuation aside ("conformance --previous FILE takes"),
    or when a flag's entry starts with the bare flag, as the standard's
    own example writes `--format`.

    Args:
        entry: The entry, in words.
        surface: The command path, and the flag when there is one.

    Returns:
        True when the entry names the surface.
    """
    tokens = [word.strip(WRAPPING) for word in entry.split()]
    wanted = list(surface)
    size = len(wanted)
    if any(tokens[at : at + size] == wanted for at in range(len(tokens) - size + 1)):
        return True
    flag = wanted[-1]
    return size > 1 and flag.startswith(FLAG_PREFIX) and tokens[:1] == [flag]


def said(surface: Sequence[str]) -> str:
    """A surface in words.

    Args:
        surface: Its words.

    Returns:
        The words, space-separated.
    """
    return " ".join(surface)


def minor_series(version: str | None) -> tuple[int, int] | None:
    """The major and minor release a version belongs to.

    Args:
        version: As the subject spells it.

    Returns:
        `(major, minor)`, or None when it isn't a version.
    """
    found = ordered(version) if version is not None else None
    if found is None:
        return None
    major, minor = (*found.release, 0)[:2]
    return major, minor


def previous_of(subject: CliSubject) -> Described | None:
    """The previous release's `--describe`, when the run was given one.

    Args:
        subject: The CLI.

    Returns:
        The document, or None.
    """
    return subject.previous.document if subject.previous is not None else None


def asked_since(subject: CliSubject, version: str) -> Changelog | None:
    """What the subject says moved after a release.

    Args:
        subject: The CLI.
        version: The release.

    Returns:
        The answer; None when the call failed or printed no JSON object.
    """
    return read_changelog(subject.attempt(since_argv(version)))


def _releases(answer: Changelog) -> tuple[ChangelogRelease, ...]:
    """An answer's release entries, none when it has no array.

    Args:
        answer: The answer.

    Returns:
        The entries that read.
    """
    return answer.releases or ()


def _deprecated_words(commands: Sequence[Marked]) -> set[tuple[str, ...]]:
    """The surfaces a document marks deprecated, as words.

    Args:
        commands: The deprecated surfaces.

    Returns:
        Their words.
    """
    return {surface.words for surface in commands}


def _named_in(
    releases: Sequence[ChangelogRelease], category: str, surface: Sequence[str]
) -> bool:
    """Whether any release lists a surface in one category.

    Args:
        releases: The entries.
        category: added, removed or deprecated.
        surface: The surface's words.

    Returns:
        True when an entry of that category names it.
    """
    for release in releases:
        entries = (
            release.deprecated_surfaces()
            if category == FIELD_DEPRECATED
            else list(release.added if category == FIELD_ADDED else release.removed)
        )
        if any(names(entry, surface) for entry in entries):
            return True
    return False


def _moved(previous: Described, current: Described) -> dict[str, list[Surface]]:
    """The surfaces that differ between two releases' `--describe`.

    Args:
        previous: The earlier document.
        current: The later one.

    Returns:
        The surfaces added, removed and newly deprecated, by category.
    """
    was = previous.surfaces()
    now = current.surfaces()
    deprecated_before = _deprecated_words(deprecated_surfaces(previous.commands))
    return {
        FIELD_ADDED: outermost(now - was),
        FIELD_REMOVED: outermost(was - now),
        FIELD_DEPRECATED: [
            surface.words
            for surface in deprecated_surfaces(current.commands)
            if surface.words not in deprecated_before
        ],
    }


def _uncovered(
    releases: Sequence[ChangelogRelease], moved: dict[str, list[Surface]], since: str
) -> list[str]:
    """What the changelog leaves out.

    Args:
        releases: The entries `changelog --since` gave.
        moved: The surfaces that moved, by category.
        since: The previous release.

    Returns:
        One problem per category no entry carries, then one per surface no
        entry names.
    """
    return [
        NO_CATEGORY.format(since=since, category=category)
        for category in CATEGORIES
        if releases and not any(release.gave(category) for release in releases)
    ] + [
        UNNAMED.format(
            surface=said(surface), how=category, since=since, category=category
        )
        for category, surfaces in moved.items()
        for surface in surfaces
        if not _named_in(releases, category, surface)
    ]


def check_changelog_coverage(
    context: ArtifactContext, definition: CheckDefinition
) -> CheckOutcome:
    """MIRI-CLI-030: `changelog --since <previous>` covers what moved.

    The previous release's `--describe` is diffed against the current
    one. Each surface added must be named in an `added` entry, each one
    removed in a `removed` entry and each newly deprecated one in a
    `deprecated` entry; a `schema_version` that moved needs a release with
    a `schema_version_change`; and, when the answer lists a release, each
    of the five categories must appear in some entry.

    Args:
        context: The subject, as the runner passes it.
        definition: The check.

    Returns:
        Failed with one violation per missing category or surface; skipped
        as comparison not possible when the previous release names no
        version; passed otherwise.
    """
    subject = subject_of(context)
    reading = subject.describe()
    current = reading.document
    previous = previous_of(subject)
    if current is None:
        return unreadable(definition, reading, LOCATION_DESCRIBE)
    if previous is None or not previous.identity.version:
        return CheckOutcome.skipped(definition, SkipReason.COMPARISON_NOT_POSSIBLE)
    since = previous.identity.version
    answer = asked_since(subject, since)
    if answer is None or answer.releases is None:
        return judged(definition, [NO_ANSWER.format(since=since)], LOCATION_CHANGELOG)
    releases = _releases(answer)
    moved = _moved(previous, current)
    problems = _uncovered(releases, moved, since)
    bumped = previous.schema_version != current.schema_version
    stated = any(release.schema_version_change is not None for release in releases)
    if bumped and not stated:
        problems.append(
            UNSTATED_SCHEMA.format(
                before=previous.schema_version,
                after=current.schema_version,
                since=since,
            )
        )
    if problems:
        return judged(definition, problems, LOCATION_CHANGELOG)
    evidence = COVERED.format(
        since=since,
        added=len(moved[FIELD_ADDED]),
        removed=len(moved[FIELD_REMOVED]),
        deprecated=len(moved[FIELD_DEPRECATED]),
        schema=SCHEMA_NOTED if bumped else "",
    )
    return CheckOutcome.passed(definition, evidence=evidence)


def _find(document: Described, surface: Surface) -> Marked | None:
    """A surface's entry in a document.

    Args:
        document: The `--describe` document.
        surface: The surface's words.

    Returns:
        Its entry, or None when the document doesn't declare it.
    """
    return next(
        (found for found in every_surface(document.commands) if found.words == surface),
        None,
    )


def _grace_problems(
    surface: Surface, previous: Described, current_version: str | None
) -> list[str]:
    """Why a removed surface had no grace period, if it hadn't.

    Args:
        surface: The removed surface.
        previous: The previous release's `--describe`.
        current_version: The current release.

    Returns:
        One problem per clause that fires.
    """
    since = previous.identity.version
    found = _find(previous, surface)
    block = found.entry.lifecycle if found is not None else None
    if block is None or not block.deprecated:
        return [NEVER_DEPRECATED.format(surface=said(surface), since=since)]
    began = minor_series(block.deprecated_since)
    problems: list[str] = []
    ended = minor_series(current_version)
    if began is not None and ended is not None and ended <= began:
        problems.append(
            INSIDE_ONE_MINOR.format(
                surface=said(surface),
                deprecated=block.deprecated_since,
                current=current_version,
            )
        )
    if began is not None and minor_series(block.removed_in) == began:
        problems.append(
            SHORT_RUNWAY.format(
                surface=said(surface),
                removed_in=block.removed_in,
                deprecated=block.deprecated_since,
            )
        )
    return problems


def _one_entry_problems(answer: Changelog | None, since: str) -> list[str]:
    """Surfaces a single release entry lists as both deprecated and removed.

    Args:
        answer: `changelog --since <previous> --json`, when it read.
        since: The previous release.

    Returns:
        One problem per such surface.
    """
    problems: list[str] = []
    for release in _releases(answer) if answer is not None else ():
        problems.extend(
            ONE_ENTRY.format(version=release.version, since=since, surface=surface)
            for surface in release.deprecated_surfaces()
            if any(names(gone, surface.split()) for gone in release.removed)
        )
    return problems


def check_grace_period(
    context: ArtifactContext, definition: CheckDefinition
) -> CheckOutcome:
    """MIRI-CLI-035: a surface works, deprecated, for a minor release before it goes.

    For each surface the previous release declared and this one doesn't:
    the previous release's `--describe` must mark it deprecated, which is
    a release where it still worked; the current release must be at least
    one minor series after its `deprecated_since`; and its `removed_in`
    must not fall in that same series. No entry of `changelog --since
    <previous>` may list a surface as deprecated and removed at once.

    Args:
        context: The subject, as the runner passes it.
        definition: The check.

    Returns:
        Excluded when nothing was removed; failed with one violation per
        clause that fires; passed otherwise.
    """
    subject = subject_of(context)
    reading = subject.describe()
    previous = previous_of(subject)
    if reading.document is None:
        return unreadable(definition, reading, LOCATION_DESCRIBE)
    removed = subject.removed_since_previous()
    if previous is None or not removed:
        return CheckOutcome.excluded(definition, NOTHING_REMOVED)
    current_version = reading.document.identity.version
    problems = [
        problem
        for surface in removed
        for problem in _grace_problems(surface, previous, current_version)
    ]
    since = previous.identity.version
    if since:
        problems.extend(_one_entry_problems(asked_since(subject, since), since))
    if problems:
        return judged(definition, problems, LOCATION_DESCRIBE)
    evidence = GRACE_HELD.format(count=len(removed), since=since)
    return CheckOutcome.passed(definition, evidence=evidence)


def _earlier_deprecations(
    history: Changelog | None, before: str
) -> list[tuple[str, str]]:
    """What the changelog says releases before one deprecated.

    Args:
        history: The whole `changelog --json`, when it read.
        before: The release they must come before.

    Returns:
        Each surface, as written, with the release that deprecated it.
    """
    bound = ordered(before)
    if history is None or bound is None:
        return []
    return [
        (surface, version)
        for surface, version in history.deprecations() or []
        if (found := ordered(version)) is not None and found < bound
    ]


def _unannounced(
    answer: Changelog | None, history: Changelog | None, since: str
) -> list[str]:
    """Removal entries with no deprecation in an earlier release.

    Args:
        answer: `changelog --since <previous> --json`, when it read.
        history: The whole `changelog --json`, when it read.
        since: The previous release.

    Returns:
        One problem per removal entry no earlier deprecation names.
    """
    problems: list[str] = []
    for release in _releases(answer) if answer is not None else ():
        earlier = _earlier_deprecations(history, release.version or "")
        problems.extend(
            UNANNOUNCED.format(version=release.version, since=since, entry=gone)
            for gone in release.removed
            if not any(names(gone, surface.split()) for surface, _ in earlier)
        )
    return problems


def check_no_silent_removals(
    context: ArtifactContext, definition: CheckDefinition
) -> CheckOutcome:
    """MIRI-CLI-037: every surface removed was deprecated in an earlier release.

    Each surface the previous release declared and this one doesn't must
    be marked deprecated in the previous release's `--describe`, its
    command marked so, or listed as deprecated by a changelog entry older
    than the current release. Each entry `changelog --since <previous>`
    lists as removed must be listed as deprecated by an earlier release.

    Args:
        context: The subject, as the runner passes it.
        definition: The check.

    Returns:
        Excluded when nothing was removed; failed with one violation per
        silent removal; passed otherwise.
    """
    subject = subject_of(context)
    reading = subject.describe()
    previous = previous_of(subject)
    if reading.document is None:
        return unreadable(definition, reading, LOCATION_DESCRIBE)
    removed = subject.removed_since_previous()
    if previous is None or not removed:
        return CheckOutcome.excluded(definition, NOTHING_REMOVED)
    since = previous.identity.version or ""
    history = read_changelog(subject.attempt(HISTORY_ARGV))
    current = reading.document.identity.version or ""
    noted = [surface for surface, _ in _earlier_deprecations(history, current)]
    marked = _deprecated_words(deprecated_surfaces(previous.commands))
    problems = [
        SILENT.format(surface=said(surface), since=since)
        for surface in removed
        if not any(surface[:end] in marked for end in range(1, len(surface) + 1))
        and not any(names(note, surface) for note in noted)
    ]
    if since:
        problems.extend(_unannounced(asked_since(subject, since), history, since))
    if problems:
        return judged(definition, problems, LOCATION_DESCRIBE)
    return CheckOutcome.passed(
        definition, evidence=ANNOUNCED.format(count=len(removed), since=since)
    )


def _release_before(history: list[str] | None, version: str) -> str | None:
    """The newest release the changelog lists before one.

    Args:
        history: The versions `changelog --json` lists.
        version: The release.

    Returns:
        The release before it; None when none comes before, or a version
        can't be ordered.
    """
    bound = ordered(version)
    if bound is None:
        return None
    earlier = [
        (found, listed)
        for listed in history or []
        if (found := ordered(listed)) is not None and found < bound
    ]
    return max(earlier)[1] if earlier else None


def _coherence_problem(
    subject: CliSubject, surface: Marked, history: list[str] | None
) -> str | None:
    """Why a deprecation is missing from its release's changelog entry, if it is.

    Args:
        subject: The CLI.
        surface: A surface whose lifecycle block names `deprecated_since`.
        history: The versions `changelog --json` lists.

    Returns:
        The problem, or None when the entry lists it.
    """
    block = surface.entry.lifecycle
    deprecated = block.deprecated_since if block is not None else None
    if not deprecated:
        return None
    before = _release_before(history, deprecated)
    asked = before or deprecated
    answer = (
        asked_since(subject, before)
        if before is not None
        else read_changelog(subject.attempt(HISTORY_ARGV))
    )
    releases = _releases(answer) if answer is not None else ()
    entry = next((r for r in releases if r.version == deprecated), None)
    if entry is None:
        return NO_ENTRY.format(surface=surface.said, deprecated=deprecated, asked=asked)
    if any(names(note, surface.words) for note in entry.deprecated_surfaces()):
        return None
    return NOT_LISTED.format(surface=surface.said, deprecated=deprecated, asked=asked)


def check_changelog_coherence(
    context: ArtifactContext, definition: CheckDefinition
) -> CheckOutcome:
    """MIRI-CLI-036: each deprecation is in the changelog of the release that made it.

    For each surface whose lifecycle block names `deprecated_since` X,
    `changelog --since <the release before X> --json` must hold an entry
    for X that lists the surface as deprecated. The release before X is
    the newest the subject's own `changelog --json` lists before it; with
    none, the whole changelog is read.

    Args:
        context: The subject, as the runner passes it.
        definition: The check.

    Returns:
        Excluded when no deprecated surface names `deprecated_since`;
        failed with one violation per deprecation the changelog misses;
        passed otherwise.
    """
    subject = subject_of(context)
    reading = subject.describe()
    if reading.document is None:
        return unreadable(definition, reading, LOCATION_DESCRIBE)
    dated = [
        surface
        for surface in deprecated_surfaces(reading.document.commands)
        if surface.entry.lifecycle is not None
        and surface.entry.lifecycle.deprecated_since
    ]
    if not dated:
        return CheckOutcome.excluded(definition, NO_SINCE_FIELD)
    history = release_versions(subject.attempt(HISTORY_ARGV))
    found = [_coherence_problem(subject, surface, history) for surface in dated]
    problems = [problem for problem in found if problem]
    if problems:
        return judged(definition, problems, LOCATION_CHANGELOG)
    return CheckOutcome.passed(definition, evidence=COHERENT.format(count=len(dated)))
