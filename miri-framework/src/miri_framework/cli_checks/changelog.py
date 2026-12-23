"""Whether `changelog --since <v> --json` answers one entry per release since v.

The version asked for is the previous release's, from `--previous`, and
otherwise the newest release before the current one in the subject's own
`changelog --json`. The answer must hold each release after that version
and up to the current one, and nothing outside those bounds.
"""

from __future__ import annotations

import json
from typing import Final

from packaging.version import InvalidVersion, Version
from pydantic import BaseModel, ConfigDict, JsonValue, ValidationError

from ..artifact import ArtifactContext
from ..engine.findings import CheckOutcome
from ..engine.models import CheckDefinition
from ..operators.cli_subject import CliSubject, Ran
from .blocks import Declared, Identity, fail, judged, read_declared
from .describe import subject_of
from .updates import run_plain, running_version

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


class ReleaseEntry(BaseModel):
    """One release in a changelog answer, as far as its version.

    Attributes:
        version: The release's version.
    """

    model_config = ConfigDict(frozen=True, extra="ignore")

    version: JsonValue = None


class ChangelogAnswer(BaseModel):
    """A changelog answer, as far as its releases.

    Attributes:
        releases: One entry per release.
    """

    model_config = ConfigDict(frozen=True, extra="ignore")

    releases: list[ReleaseEntry] | None = None


def release_versions(ran: Ran) -> list[str] | None:
    """The versions a changelog answer lists, in its order.

    Args:
        ran: The invocation.

    Returns:
        The versions; None when the exit was non-zero or the answer isn't
        a document grouped per release.
    """
    if ran.returncode != 0:
        return None
    try:
        answer = ChangelogAnswer.model_validate(json.loads(ran.stdout))
    except (ValueError, ValidationError):
        return None
    if answer.releases is None:
        return None
    versions = [entry.version for entry in answer.releases]
    if not all(isinstance(version, str) and version for version in versions):
        return None
    return [str(version) for version in versions]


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
    if isinstance(identity.version, str) and identity.version:
        return identity.version
    return running_version(subject)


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
    try:
        version = Declared.model_validate(previous).identity.version
    except ValidationError:
        return None
    return version if isinstance(version, str) and version else None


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
    read = read_declared(subject, definition)
    if isinstance(read, CheckOutcome):
        return read
    current = _current(subject, read[1].identity)
    if current is None:
        return fail(definition, [NO_CURRENT], LOCATION_CHANGELOG)
    whole = run_plain(subject, HISTORY_ARGV)
    history = None if isinstance(whole, str) else release_versions(whole)
    chosen = since_version(subject, history, current)
    if chosen is None:
        return fail(definition, [NO_HISTORY], LOCATION_CHANGELOG)
    since, why = chosen
    ran = run_plain(subject, (CHANGELOG, "--since", since, "--json"))
    if isinstance(ran, str):
        problem = NOT_RUN.format(since=since, problem=ran)
        return fail(definition, [problem], LOCATION_CHANGELOG)
    if ran.returncode != 0:
        problem = EXITED.format(since=since, code=ran.returncode, why=why)
        return fail(definition, [problem], LOCATION_CHANGELOG)
    listed = release_versions(ran)
    if listed is None:
        return fail(definition, [NOT_GROUPED.format(since=since)], LOCATION_CHANGELOG)
    problems = _bound_problems(listed, since, current, history)
    if problems:
        return judged(definition, problems, LOCATION_CHANGELOG)
    evidence = ASKED.format(since=since, why=why, versions=", ".join(listed) or "none")
    return CheckOutcome.passed(definition, evidence=evidence)
