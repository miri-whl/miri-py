"""Whether `changelog --since <v> --json` answers one entry per release since v.

The version asked for is the previous release's, from `--previous`, and
otherwise the newest release before the current one in the subject's own
`changelog --json`. The answer must hold each release after that version
and up to the current one, and nothing outside those bounds.
"""

from __future__ import annotations

from typing import Final

from packaging.version import InvalidVersion, Version
from pydantic import Field, StrictStr

from ..artifact import ArtifactContext
from ..engine.findings import CheckOutcome
from ..engine.models import CheckDefinition
from ..foreign import Foreign
from ..operators.cli_subject import Attempt, CliSubject
from ..operators.described import Identity
from .blocks import fail, judged, unreadable
from .describe import LOCATION_DESCRIBE, subject_of
from .updates import running_version

CHANGELOG: Final[str] = "changelog"
HISTORY_ARGV: Final[tuple[str, ...]] = (CHANGELOG, "--json")
LOCATION_CHANGELOG: Final[str] = "changelog --since"
FROM_PREVIOUS: Final[str] = "the --previous release"
FROM_HISTORY: Final[str] = "the newest release before the current one"
FROM_CURRENT: Final[str] = "the current release, since none comes before it"

NO_CURRENT: Final[str] = (
    "neither identity.version nor --version names the current version"
)
NO_HISTORY: Final[str] = (
    "changelog --json printed no release history, and no --previous release "
    "names a version to ask --since for"
)
NOT_RUN: Final[str] = "changelog --since {since} --json did not finish: {problem}"
EXITED: Final[str] = "changelog --since {since} --json exited {code} for {why}"
NOT_GROUPED: Final[str] = (
    "changelog --since {since} --json printed no JSON document with a releases "
    "array of entries that each name a version"
)
AT_OR_BEFORE: Final[str] = (
    "lists {version}, at or before --since {since}: the bound is ignored"
)
AFTER_CURRENT: Final[str] = "lists {version}, newer than the current version {current}"
OMITS: Final[str] = (
    "omits {version}, which changelog --json lists between {since} and {current}"
)
ASKED: Final[str] = "asked --since {since}, {why}, and got {versions}"


FIELD_RELEASES: Final[str] = "releases"
FIELD_VERSION: Final[str] = "version"
#: The two ends of a `schema_version_change`, as the standard spells them.
FIELD_FROM: Final[str] = "from"
FIELD_TO: Final[str] = "to"


class DeprecationNote(Foreign):
    """One `deprecated` entry in a release, as far as its surface.

    Attributes:
        surface: The surface, as the changelog writes it.
    """

    surface: StrictStr | None = None


class SchemaChange(Foreign):
    """A release's `schema_version_change`, as far as its two ends.

    Attributes:
        before: The version the release moved from.
        after: The version it moved to.
    """

    before: StrictStr | None = Field(default=None, alias=FIELD_FROM)
    after: StrictStr | None = Field(default=None, alias=FIELD_TO)


class ChangelogRelease(Foreign):
    """One release in a changelog answer.

    Attributes:
        version: The release's version.
        added: What it added, the entries that are strings.
        removed: What it removed, the entries that are strings.
        deprecated: What it deprecated, the entries that read.
        schema_version_change: Its `schema_version` bump, when it gives
            one as an object.
    """

    version: StrictStr | None = None
    added: tuple[StrictStr, ...] = ()
    removed: tuple[StrictStr, ...] = ()
    deprecated: tuple[DeprecationNote, ...] = ()
    schema_version_change: SchemaChange | None = None

    def deprecated_surfaces(self) -> list[str]:
        """The surfaces the release deprecated.

        Returns:
            Each one named by a string that isn't blank.
        """
        return [
            note.surface
            for note in self.deprecated
            if note.surface is not None and note.surface.strip()
        ]


class Changelog(Foreign):
    """A `changelog --json` answer.

    Attributes:
        releases: One entry per release that read; None when the answer
            has no releases array.
    """

    releases: tuple[ChangelogRelease, ...] | None = None

    def versions(self) -> list[str] | None:
        """The versions the answer lists, in its order, when it is grouped per release.

        Returns:
            The versions; None when there is no releases array, an entry
            isn't an object, or an entry names no version.
        """
        if self.releases is None or self.unread(FIELD_RELEASES):
            return None
        versions = [release.version for release in self.releases if release.version]
        return versions if len(versions) == len(self.releases) else None

    def deprecations(self) -> list[tuple[str, str]] | None:
        """What each release deprecated, read item by item.

        Returns:
            Each surface with the release that deprecated it, as written;
            None when there is no releases array.
        """
        if self.releases is None:
            return None
        return [
            (surface, str(release.written(FIELD_VERSION)))
            for release in self.releases
            for surface in release.deprecated_surfaces()
        ]


def read_changelog(attempt: Attempt) -> Changelog | None:
    """Read a changelog invocation's answer.

    Args:
        attempt: The invocation.

    Returns:
        The answer; None when it didn't exit 0 or printed no JSON object.
    """
    ran = attempt.succeeded()
    return Changelog.parse(ran.stdout) if ran is not None else None


def release_versions(attempt: Attempt) -> list[str] | None:
    """The versions a changelog answer lists, in its order.

    Args:
        attempt: The invocation.

    Returns:
        The versions; None when the exit was non-zero or the answer isn't
        a document grouped per release.
    """
    changelog = read_changelog(attempt)
    return changelog.versions() if changelog is not None else None


def ordered(version: str) -> Version | None:
    """A version the judge can compare.

    Args:
        version: As the subject spells it.

    Returns:
        The parsed version, or None when it isn't one packaging can order.
    """
    try:
        return Version(version)
    except InvalidVersion:
        return None


def _current(subject: CliSubject, identity: Identity) -> str | None:
    """The current version: `--describe`'s, else `--version`'s.

    Args:
        subject: The CLI.
        identity: Its identity block.

    Returns:
        The version, or None.
    """
    return identity.version or running_version(subject)


def previous_version(subject: CliSubject) -> str | None:
    """The version the previous release's `--describe` gives.

    Args:
        subject: The CLI, which carries the previous release when given.

    Returns:
        Its `identity.version`, or None when there is no previous release
        or it names no version.
    """
    previous = subject.previous.document if subject.previous is not None else None
    if previous is None:
        return None
    return previous.identity.version or None


def since_version(
    subject: CliSubject, history: list[str] | None, current: str
) -> tuple[str, str] | None:
    """The version to ask `--since` for, and why that one.

    Args:
        subject: The CLI, which carries the previous release when given.
        history: The subject's whole changelog, when it printed one.
        current: The current version.

    Returns:
        The version and the reason; None when nothing names one.
    """
    released = previous_version(subject)
    if released is not None:
        return released, FROM_PREVIOUS
    if history is None:
        return None
    now = ordered(current)
    earlier = [
        (found, version)
        for version in history
        if (found := ordered(version)) is not None and now is not None and found < now
    ]
    if earlier:
        return max(earlier)[1], FROM_HISTORY
    return current, FROM_CURRENT


def _bound_problems(
    listed: list[str], since: str, current: str, history: list[str] | None
) -> list[str]:
    """Releases outside the bounds, and releases the answer left out.

    Args:
        listed: What `--since` answered.
        since: The version asked for.
        current: The current version.
        history: The subject's whole changelog, when it printed one.

    Returns:
        One problem per release out of bounds or missing; none when the
        bounds can't be ordered.
    """
    low, high = ordered(since), ordered(current)
    if low is None or high is None:
        return []
    problems = []
    for version in listed:
        found = ordered(version)
        if found is not None and found <= low:
            problems.append(AT_OR_BEFORE.format(version=version, since=since))
        elif found is not None and found > high:
            problems.append(AFTER_CURRENT.format(version=version, current=current))
    for version in history or []:
        found = ordered(version)
        if found is not None and low < found <= high and version not in listed:
            problems.append(OMITS.format(version=version, since=since, current=current))
    return problems


def check_changelog_since(
    context: ArtifactContext, definition: CheckDefinition
) -> CheckOutcome:
    """`changelog --since <v> --json` lists each release after v, up to the current one.

    Clauses: it exits non-zero for a version in the release history; it
    ignores the bound (a release at or before v) or reaches past the
    current version; or its stdout isn't a JSON document grouped per
    release. With the subject's whole changelog in hand, a release it
    lists between the bounds and the answer leaves out also fires.

    Args:
        context: The subject, as the runner passes it.
        definition: The check.

    Returns:
        Failed with one violation per clause that fires; passed otherwise.
    """
    subject = subject_of(context)
    reading = subject.describe()
    declared = reading.blocks()
    if declared is None:
        return unreadable(definition, reading, LOCATION_DESCRIBE)
    current = _current(subject, declared.identity)
    if current is None:
        return fail(definition, [NO_CURRENT], LOCATION_CHANGELOG)
    history = release_versions(subject.attempt(HISTORY_ARGV))
    chosen = since_version(subject, history, current)
    if chosen is None:
        return fail(definition, [NO_HISTORY], LOCATION_CHANGELOG)
    since, why = chosen
    attempt = subject.attempt((CHANGELOG, "--since", since, "--json"))
    if attempt.ran is None:
        problem = NOT_RUN.format(since=since, problem=attempt.problem)
        return fail(definition, [problem], LOCATION_CHANGELOG)
    if attempt.ran.returncode != 0:
        problem = EXITED.format(since=since, code=attempt.ran.returncode, why=why)
        return fail(definition, [problem], LOCATION_CHANGELOG)
    listed = release_versions(attempt)
    if listed is None:
        return fail(definition, [NOT_GROUPED.format(since=since)], LOCATION_CHANGELOG)
    problems = _bound_problems(listed, since, current, history)
    if problems:
        return judged(definition, problems, LOCATION_CHANGELOG)
    evidence = ASKED.format(since=since, why=why, versions=", ".join(listed) or "none")
    return CheckOutcome.passed(definition, evidence=evidence)
