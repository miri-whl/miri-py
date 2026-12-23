"""Whether deprecations are declared where a caller looks, and lead somewhere.

031 asks that every deprecated surface carry a `lifecycle` block in
`--describe`. 032 asks that each block say when the deprecation began and
when the surface goes or what replaces it. 038 asks that each replacement,
and each command a removal error suggests, name a surface the current
`--describe` declares. All three are conditional: a tool that deprecates
and removes nothing is excluded.
"""

from __future__ import annotations

import json
import re
from typing import Final

from pydantic import BaseModel, ConfigDict, JsonValue, ValidationError

from ..artifact import ArtifactContext
from ..engine.findings import CheckOutcome
from ..engine.models import CheckDefinition
from ..operators.cli_subject import CliSubject, Ran
from .blocks import fail
from .changelog import HISTORY_ARGV, ordered
from .describe import FIELD_COMMANDS, LOCATION_DESCRIBE, subject_of
from .surfaces import (
    DEAD_ENDS,
    CommandEntry,
    LifecycleBlock,
    Marked,
    command_entries,
    deprecated_surfaces,
    every_surface,
    resolve,
    resolve_anywhere,
)
from .updates import run_plain

JSON_FLAG: Final[str] = "--json"
#: A command in a suggestion is the text between backticks.
CODE_SPAN: Final[re.Pattern[str]] = re.compile(r"`([^`]+)`")

NOTHING_DEPRECATED: Final[str] = (
    "no lifecycle block says deprecated, and no changelog entry deprecates a "
    "surface --describe still declares"
)
NO_DEPRECATED_BLOCK: Final[str] = "no lifecycle block in --describe says deprecated"
NOTHING_TO_RESOLVE: Final[str] = (
    "no lifecycle block names a replacement, and no removal error suggests a "
    "command in backticks"
)
NO_BLOCK: Final[str] = (
    "{surface}: changelog --json deprecates it in {version}, but its --describe "
    "entry carries no lifecycle block"
)
NOT_DEPRECATED: Final[str] = (
    "{surface}: changelog --json deprecates it in {version}, but its lifecycle "
    "status is {status!r}"
)
NO_SINCE: Final[str] = "{surface}: deprecated, with no deprecated_since"
BAD_SINCE: Final[str] = "{surface}: deprecated_since {value!r} is not a version"
NO_EXIT: Final[str] = (
    "{surface}: deprecated, with neither removed_in nor replacement, so a caller "
    "knows to leave but not when or where to"
)
BAD_REMOVED_IN: Final[str] = "{surface}: removed_in {value!r} is not a version"
EMPTY_REPLACEMENT: Final[str] = "{surface}: replacement is {value!r}"
UNRESOLVED: Final[str] = (
    "{surface}: replacement {replacement!r} names no command or flag in --describe"
)
DEAD_END: Final[str] = (
    "{surface}: replacement {replacement!r} leads to {target}, which is {status} "
    "itself"
)
SUGGESTS_NOTHING: Final[str] = (
    "{removed}: the removal error suggests `{span}`, which names no command or "
    "flag in --describe"
)
READ_SOURCES: Final[str] = (
    "checked {count} deprecated surfaces against --describe and changelog --json{note}; "
    "stderr warnings and documentation are not read"
)
NO_CHANGELOG: Final[str] = (
    " (changelog --json gave no release history, so --describe alone)"
)
RESOLVED: Final[str] = (
    "resolved {replacements} replacements against --describe, and {spans} commands "
    "suggested by {removed} removal errors; {plain} suggestions name no command in "
    "backticks and are not judged"
)


class DeprecationNote(BaseModel):
    """One `deprecated` entry in a changelog release, as far as its surface.

    Attributes:
        surface: The surface, as the changelog writes it.
    """

    model_config = ConfigDict(frozen=True, extra="ignore")

    surface: JsonValue = None


class ReleaseNotes(BaseModel):
    """One changelog release, as far as its version and deprecations.

    Attributes:
        version: The release.
        deprecated: What it deprecated.
    """

    model_config = ConfigDict(frozen=True, extra="ignore")

    version: JsonValue = None
    deprecated: JsonValue = None

    def surfaces(self) -> list[str]:
        """The surfaces the release deprecated.

        Returns:
            Each one named as a string.
        """
        found: list[str] = []
        for item in self.deprecated if isinstance(self.deprecated, list) else []:
            try:
                note = DeprecationNote.model_validate(item)
            except ValidationError:
                continue
            if isinstance(note.surface, str) and note.surface.strip():
                found.append(note.surface)
        return found


class ChangelogHistory(BaseModel):
    """A changelog answer, as far as its releases.

    Attributes:
        releases: Its releases, as written.
    """

    model_config = ConfigDict(frozen=True, extra="ignore")

    releases: JsonValue = None

    def notes(self) -> list[ReleaseNotes]:
        """The releases that read.

        Returns:
            Each release.
        """
        found: list[ReleaseNotes] = []
        for item in self.releases if isinstance(self.releases, list) else []:
            try:
                found.append(ReleaseNotes.model_validate(item))
            except ValidationError:
                continue
        return found


class RemovalError(BaseModel):
    """The `error` of a removal answer, as far as its suggestions.

    Attributes:
        suggestions: What it suggests instead.
    """

    model_config = ConfigDict(frozen=True, extra="ignore")

    suggestions: JsonValue = None


class RemovalAnswer(BaseModel):
    """A removal answer, as far as its error.

    Attributes:
        error: The error object.
    """

    model_config = ConfigDict(frozen=True, extra="ignore")

    error: RemovalError | None = None


def _commands(subject: CliSubject) -> list[CommandEntry] | str:
    """The subject's commands, or why `--describe` gave none.

    Args:
        subject: The CLI.

    Returns:
        The top-level command entries, or the problem.
    """
    reading = subject.describe()
    if reading.document is None:
        return reading.problem
    return command_entries(reading.document.get(FIELD_COMMANDS))


def changelog_deprecations(subject: CliSubject) -> list[tuple[str, str]] | None:
    """What `changelog --json` says each release deprecated.

    Args:
        subject: The CLI.

    Returns:
        Each surface with the release that deprecated it; None when the
        changelog gives no release history.
    """
    ran = run_plain(subject, HISTORY_ARGV)
    if not isinstance(ran, Ran) or ran.returncode != 0:
        return None
    try:
        history = ChangelogHistory.model_validate(json.loads(ran.stdout))
    except (ValueError, ValidationError):
        return None
    if not isinstance(history.releases, list):
        return None
    return [
        (surface, str(release.version))
        for release in history.notes()
        for surface in release.surfaces()
    ]


def _block_problem(surface: Marked, version: str) -> str | None:
    """Why a surface the changelog deprecates fails 031, if it does.

    Args:
        surface: The surface.
        version: The release the changelog says deprecated it.

    Returns:
        The problem, or None when its block says deprecated.
    """
    block = surface.entry.block()
    if block is None:
        return NO_BLOCK.format(surface=surface.said, version=version)
    if not block.deprecated:
        return NOT_DEPRECATED.format(
            surface=surface.said, version=version, status=block.status
        )
    return None


def check_lifecycle_blocks(
    context: ArtifactContext, definition: CheckDefinition
) -> CheckOutcome:
    """MIRI-CLI-031: every deprecated surface carries a lifecycle block.

    A surface is deprecated when its `--describe` block says so, or when a
    release in `changelog --json` lists it under `deprecated`. Each surface
    the changelog deprecates that `--describe` still declares must carry a
    block with status `deprecated`; one `--describe` no longer declares is
    gone, which is the removal checks' business. A bare flag in the
    changelog names that flag on any command declaring it, and one of them
    carrying the block is enough. Warnings on stderr and the documentation
    are not read (the owner's decision for J4).

    Args:
        context: The subject, as the runner passes it.
        definition: The check.

    Returns:
        Excluded when nothing is deprecated; failed with one violation per
        surface missing its block; passed otherwise.
    """
    subject = subject_of(context)
    commands = _commands(subject)
    if isinstance(commands, str):
        return fail(definition, [commands], LOCATION_DESCRIBE)
    declared = {surface.words for surface in deprecated_surfaces(commands)}
    noted = changelog_deprecations(subject)
    problems: list[str] = []
    for written, version in noted or []:
        found = resolve_anywhere(written.split(), commands)
        if not found:
            continue
        declared |= {surface.words for surface in found}
        verdicts = [_block_problem(surface, version) for surface in found]
        if all(verdicts):
            problems.append(next(v for v in verdicts if v))
    if not declared:
        return CheckOutcome.excluded(definition, NOTHING_DEPRECATED)
    if problems:
        return fail(definition, problems, LOCATION_DESCRIBE)
    note = "" if noted is not None else NO_CHANGELOG
    return CheckOutcome.passed(
        definition, evidence=READ_SOURCES.format(count=len(declared), note=note)
    )


def _given(value: JsonValue) -> bool:
    """Whether a lifecycle field is populated.

    Args:
        value: The field, as written.

    Returns:
        False when it is absent, or a string of nothing but spaces.
    """
    return value is not None and not (isinstance(value, str) and not value.strip())


def _version_problem(template: str, surface: str, value: JsonValue) -> list[str]:
    """Why a populated lifecycle version field is unusable, if it is.

    Args:
        template: The message for an unusable value.
        surface: The surface.
        value: The field, as written.

    Returns:
        The problem; empty when the value is a version.
    """
    if isinstance(value, str) and ordered(value) is not None:
        return []
    return [template.format(surface=surface, value=value)]


def block_problems(surface: str, block: LifecycleBlock) -> list[str]:
    """What a deprecated surface's lifecycle block leaves out or gets wrong.

    Args:
        surface: The surface, in words.
        block: Its block, which says deprecated.

    Returns:
        The problems; empty when the block is complete.
    """
    problems: list[str] = []
    if not _given(block.deprecated_since):
        problems.append(NO_SINCE.format(surface=surface))
    else:
        problems.extend(_version_problem(BAD_SINCE, surface, block.deprecated_since))
    if not _given(block.removed_in) and block.replacement is None:
        problems.append(NO_EXIT.format(surface=surface))
    if _given(block.removed_in):
        problems.extend(_version_problem(BAD_REMOVED_IN, surface, block.removed_in))
    if block.replacement is not None and not (
        isinstance(block.replacement, str) and _given(block.replacement)
    ):
        problems.append(
            EMPTY_REPLACEMENT.format(surface=surface, value=block.replacement)
        )
    return problems


def check_two_phase_fields(
    context: ArtifactContext, definition: CheckDefinition
) -> CheckOutcome:
    """MIRI-CLI-032: each deprecation says when it began and where it ends.

    Every block with status `deprecated` needs `deprecated_since`, and
    `removed_in` or `replacement`. A populated version field must be a
    version, and a replacement must not be empty.

    Args:
        context: The subject, as the runner passes it.
        definition: The check.

    Returns:
        Excluded when no block says deprecated; failed with one violation
        per gap; passed otherwise.
    """
    commands = _commands(subject_of(context))
    if isinstance(commands, str):
        return fail(definition, [commands], LOCATION_DESCRIBE)
    marked = deprecated_surfaces(commands)
    if not marked:
        return CheckOutcome.excluded(definition, NO_DEPRECATED_BLOCK)
    problems = [
        problem
        for surface in marked
        for problem in block_problems(
            surface.said, surface.entry.block() or LifecycleBlock()
        )
    ]
    if problems:
        return fail(definition, problems, LOCATION_DESCRIBE)
    return CheckOutcome.passed(definition)


def replacement_problems(surface: Marked, commands: list[CommandEntry]) -> list[str]:
    """Why a surface's replacement doesn't lead anywhere, if it doesn't.

    Args:
        surface: A surface whose block names a replacement.
        commands: The document's top-level entries.

    Returns:
        The problems; empty when the replacement resolves to live surfaces.
    """
    block = surface.entry.block()
    replacement = block.replacement if block is not None else None
    if not isinstance(replacement, str) or not replacement.strip():
        return []
    targets = resolve(replacement.split(), commands, within=surface.path)
    if targets is None:
        return [UNRESOLVED.format(surface=surface.said, replacement=replacement)]
    problems: list[str] = []
    for target in targets:
        target_block = target.entry.block()
        if target_block is not None and target_block.status in DEAD_ENDS:
            problems.append(
                DEAD_END.format(
                    surface=surface.said,
                    replacement=replacement,
                    target=target.said,
                    status=target_block.status,
                )
            )
    return problems


def _suggested(span: str, commands: list[CommandEntry]) -> bool:
    """Whether a command in a suggestion names a declared surface.

    A suggestion may lead with the program's own name (`miri score`), so
    the words are tried as written and without their first word.

    Args:
        span: The text between backticks.
        commands: The document's top-level entries.

    Returns:
        True when it resolves either way.
    """
    words = span.split()
    return resolve(words, commands) is not None or (
        len(words) > 1 and resolve(words[1:], commands) is not None
    )


def suggestion_problems(
    subject: CliSubject, commands: list[CommandEntry]
) -> tuple[list[str], int, int, int]:
    """Whether each removal error suggests commands that exist.

    Each removed surface (as MIRI-CLI-033 finds them) is invoked with
    `--json`; each command in backticks in its error's suggestions must
    resolve against `--describe`. An answer that isn't an error envelope is
    MIRI-CLI-033's business and is passed over here.

    Args:
        subject: The CLI.
        commands: The document's top-level entries.

    Returns:
        The problems, how many removed surfaces answered, how many commands
        were judged, and how many suggestions named none.
    """
    problems: list[str] = []
    answered = spans = plain = 0
    for argv in subject.removed_surfaces():
        ran = run_plain(subject, (JSON_FLAG, *argv))
        if not isinstance(ran, Ran):
            continue
        try:
            answer = RemovalAnswer.model_validate(json.loads(ran.stdout))
        except (ValueError, ValidationError):
            continue
        suggestions = answer.error.suggestions if answer.error is not None else None
        if not isinstance(suggestions, list):
            continue
        answered += 1
        for suggestion in suggestions:
            found = CODE_SPAN.findall(suggestion) if isinstance(suggestion, str) else []
            plain += not found
            for span in found:
                spans += 1
                if not _suggested(span, commands):
                    problems.append(
                        SUGGESTS_NOTHING.format(removed=" ".join(argv), span=span)
                    )
    return problems, answered, spans, plain


def check_replacements_resolve(
    context: ArtifactContext, definition: CheckDefinition
) -> CheckOutcome:
    """MIRI-CLI-038: every replacement names a live surface in `--describe`.

    Each lifecycle block's `replacement` must resolve against the current
    `--describe` (a leading flag names a flag of the same command), and
    what it resolves to must not be deprecated or removed itself. Each
    command a removal error suggests in backticks must resolve too, with
    or without a leading program name (the owner's decision for J4); a
    suggestion with no command in backticks is counted and not judged.

    Args:
        context: The subject, as the runner passes it.
        definition: The check.

    Returns:
        Excluded when there is nothing to resolve; failed with one
        violation per replacement or suggestion that leads nowhere; passed
        otherwise.
    """
    subject = subject_of(context)
    commands = _commands(subject)
    if isinstance(commands, str):
        return fail(definition, [commands], LOCATION_DESCRIBE)
    replacing = [
        surface
        for surface in every_surface(commands)
        if (block := surface.entry.block()) is not None
        and isinstance(block.replacement, str)
    ]
    problems = [
        problem
        for surface in replacing
        for problem in replacement_problems(surface, commands)
    ]
    suggested, answered, spans, plain = suggestion_problems(subject, commands)
    problems.extend(suggested)
    if not replacing and not spans:
        return CheckOutcome.excluded(definition, NOTHING_TO_RESOLVE)
    if problems:
        return fail(definition, problems, LOCATION_DESCRIBE)
    evidence = RESOLVED.format(
        replacements=len(replacing), spans=spans, removed=answered, plain=plain
    )
    return CheckOutcome.passed(definition, evidence=evidence)
