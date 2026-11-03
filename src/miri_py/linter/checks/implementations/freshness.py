"""The freshness four (MIRI-PY-041..044): stale becomes visible.

changelog.json is the machine-readable release history 0.6.0 added so
"what was fixed" can reach a consumer's tooling. These checks make its
absence-when-owed, its silence about the shipping version, and its
disagreements with the measured API delta into verdicts — every clause
a pure function of this wheel and, where declared, the previous one.
The condition-before-capability precedence is MIRI-PY-030's, reused
verbatim through the same helper.
"""

from __future__ import annotations

from typing import Final

import jsonschema
from packaging.version import InvalidVersion, Version

from miri_framework.engine.findings import CheckOutcome, SkipReason, Violation
from miri_framework.engine.models import CheckDefinition
from miri_framework.json_types import JsonObject
from miri_py.constants.files import ProjectDirectory

from ..constants import (
    FIELD_METHODS,
    FIELD_NAME,
    FILE_SDK_MANIFEST,
    QUALIFIED_NAME_SEPARATOR,
)
from ..context import WheelContext
from .history import _absent_prior_release

FILE_CHANGELOG: Final[str] = "changelog.json"
SCHEMA_CHANGELOG: Final[str] = "changelog-v1.json"
FIELD_RELEASES: Final[str] = "releases"
FIELD_VERSION: Final[str] = "version"
FIELD_SYMBOLS: Final[str] = "symbols"
FIELD_SYMBOL: Final[str] = "symbol"
FIELD_API_INDEX: Final[str] = "api_index"
#: What makes two api_index entries the same INTERFACE rather than the
#: same name. `signature` is the field the standard's clause has in mind
#: and it is optional — absent from its own sample SDK and from what we
#: generate — so it is listed first and the rest carry the clause until
#: it becomes required (the standard puts that in 0.8.0).
SHAPE_FIELDS: Final[tuple[str, ...]] = (
    "signature",
    "type",
    "parameters",
    "returns",
)
#: Entry lists whose `symbols` must resolve in the CURRENT release.
CURRENT_SIDE: Final[tuple[str, ...]] = ("added", "changed", "fixed")
#: Entry lists whose `symbols` must resolve in the PREVIOUS release.
PREVIOUS_SIDE: Final[tuple[str, ...]] = ("removed", "deprecated")


def _changelog(context: WheelContext) -> dict | None:
    """The parsed changelog document, when present and parseable.

    Args:
        context: The wheel under analysis.

    Returns:
        The document, or None.
    """
    document, _error = context.agent_metadata_json(FILE_CHANGELOG)
    return document if isinstance(document, dict) else None


def _surface(context: WheelContext) -> dict[str, JsonObject] | None:
    """A wheel's api_index, name to the entry that describes it.

    This returned the key SET, which is why `check_delta_covered` could
    only ever see a name appear or disappear. The check's own MUST says
    "added to, removed from, **or changed in**", and a symbol that keeps
    its name and changes shape is the third case — the one the standard
    reports as 128 of 270 real API updates, and the one that produces
    generated code mixing old and new API because the name still
    resolves and the call is wrong.

    Args:
        context: The wheel to read.

    Returns:
        Each entry by name, or None when the manifest is unreadable. An
        entry that is not an object becomes an empty one, so a malformed
        index compares equal to itself rather than raising.
    """
    document, _error = context.agent_metadata_json(FILE_SDK_MANIFEST)
    if not isinstance(document, dict):
        return None
    index = document.get(FIELD_API_INDEX)
    if not isinstance(index, dict):
        return None
    surface: dict[str, JsonObject] = {}
    for name, entry in index.items():
        body = entry if isinstance(entry, dict) else {}
        surface[str(name)] = body
        # Methods are flattened in under `Class.method`, so a method
        # that disappears or changes shape is a delta like any other.
        # Reading only the top level meant the standard's own example
        # for this check — removing `Client.legacy_fetch` — produced no
        # delta at all.
        methods = body.get(FIELD_METHODS)
        if isinstance(methods, dict):
            for method, detail in methods.items():
                qualified = f"{name}{QUALIFIED_NAME_SEPARATOR}{method}"
                surface[qualified] = detail if isinstance(detail, dict) else {}
        elif isinstance(methods, list):
            for item in methods:
                if not isinstance(item, dict):
                    continue
                method = item.get(FIELD_NAME)
                if isinstance(method, str):
                    qualified = f"{name}{QUALIFIED_NAME_SEPARATOR}{method}"
                    surface[qualified] = item
    return surface


def _shape(entry: JsonObject) -> JsonObject:
    """The parts of an api_index entry that describe an interface's shape.

    The standard's clause names `type` and "signature-bearing fields".
    `signature` is the field it has in mind and it is optional — the
    standard's own sample SDK omits it on every entry, and so does our
    generator, so a comparison keyed on it alone never fires. These are
    the signature-bearing fields we do populate, so the clause is
    enforceable now rather than after `signature` becomes required.

    Deliberately excluded: `purpose`, `complexity` and `file`. Prose
    being reworded is not an API change, and moving a symbol between
    modules without changing how it is called is not one either — both
    would make the check fire on edits a consumer does not care about,
    which is how a MUST earns a reputation for noise.

    Args:
        entry: One api_index entry.

    Returns:
        Only the shape-bearing keys the entry actually carries.
    """
    return {field: entry[field] for field in SHAPE_FIELDS if field in entry}


def check_changelog_valid(
    context: WheelContext, definition: CheckDefinition
) -> CheckOutcome:
    """MIRI-PY-041: changelog.json present and valid, from release two.

    Args:
        context: The wheel under analysis.
        definition: The standard definition of this check.

    Returns:
        The check outcome.
    """
    if context.previous_wheel is None:
        return _absent_prior_release(context, definition)
    document, parse_error = context.agent_metadata_json(FILE_CHANGELOG)
    if parse_error is not None:
        return CheckOutcome.failed(
            definition,
            [Violation.for_check(definition, parse_error, location=FILE_CHANGELOG)],
        )
    if not isinstance(document, dict):
        return CheckOutcome.failed(
            definition,
            [
                Violation.for_check(
                    definition,
                    "a previous release exists and agent-metadata/ ships "
                    "no changelog.json",
                    location=FILE_CHANGELOG,
                )
            ],
        )
    import json
    from importlib import resources

    schema = json.loads(
        (
            resources.files("miri_py") / ProjectDirectory.SCHEMAS / SCHEMA_CHANGELOG
        ).read_text()
    )
    errors = sorted(jsonschema.Draft7Validator(schema).iter_errors(document), key=str)
    if errors:
        return CheckOutcome.failed(
            definition,
            [
                Violation.for_check(
                    definition, errors[0].message, location=FILE_CHANGELOG
                )
            ],
        )
    versions = []
    for release in document.get(FIELD_RELEASES, []):
        try:
            versions.append(Version(str(release.get(FIELD_VERSION, ""))))
        except InvalidVersion:
            return CheckOutcome.failed(
                definition,
                [
                    Violation.for_check(
                        definition,
                        f"release version {release.get(FIELD_VERSION)!r} "
                        "does not parse as PEP 440",
                        location=FILE_CHANGELOG,
                    )
                ],
            )
    if versions != sorted(versions, reverse=True):
        return CheckOutcome.failed(
            definition,
            [
                Violation.for_check(
                    definition,
                    "releases are not ordered newest-first",
                    location=FILE_CHANGELOG,
                )
            ],
        )
    return CheckOutcome.passed(definition)


def check_version_silence(
    context: WheelContext, definition: CheckDefinition
) -> CheckOutcome:
    """MIRI-PY-042: the changelog describes the release it ships in.

    Args:
        context: The wheel under analysis.
        definition: The standard definition of this check.

    Returns:
        The check outcome; absent changelog is not this check's
        subject (041 owns presence), so it is excluded then.
    """
    document = _changelog(context)
    if document is None:
        return CheckOutcome.skipped(definition, SkipReason.CONDITION_NOT_APPLICABLE)
    releases = document.get(FIELD_RELEASES) or []
    newest = str(releases[0].get(FIELD_VERSION, "")) if releases else ""
    wheel_version = context.declared_version or ""
    try:
        matches = Version(newest) == Version(wheel_version)
    except InvalidVersion:
        return CheckOutcome.failed(
            definition,
            [
                Violation.for_check(
                    definition,
                    f"releases[0].version {newest!r} does not parse as PEP 440",
                    location=FILE_CHANGELOG,
                )
            ],
        )
    if not matches:
        return CheckOutcome.failed(
            definition,
            [
                Violation.for_check(
                    definition,
                    f"newest changelog entry is {newest}, the wheel is "
                    f"{wheel_version} — the release that ships this "
                    "document is not described by it",
                    location=FILE_CHANGELOG,
                )
            ],
        )
    return CheckOutcome.passed(definition)


def check_uncovered_delta(
    context: WheelContext, definition: CheckDefinition
) -> CheckOutcome:
    """MIRI-PY-043: the measured API delta is covered by entries.

    Args:
        context: The wheel under analysis (requires previous-release).
        definition: The standard definition of this check.

    Returns:
        The check outcome.
    """
    previous = context.previous_wheel
    if previous is None:
        return _absent_prior_release(context, definition)
    current_surface = _surface(context)
    previous_surface = _surface(previous)
    if current_surface is None or previous_surface is None:
        return CheckOutcome.skipped(definition, SkipReason.PREVIOUS_RELEASE_UNAVAILABLE)
    delta = _measured_delta(current_surface, previous_surface)
    if not delta:
        # `check-v3`: "if whether it applies cannot be settled the check
        # is FORFEITED, because an unsettled condition is ignorance
        # rather than scope." An empty delta over a COMPLETE index
        # settles the condition: nothing changed. Over an index that
        # dropped definitions to bare-name collisions it settles
        # nothing, because the symbols that could have changed were
        # never on either side of the comparison. A release that
        # deleted one of them produces the same empty delta as a
        # release that changed nothing.
        #
        # Decided from the wheel, with no execution: the sources are in
        # the archive, so same-named public definitions can be counted
        # statically.
        if context.definitions_the_index_cannot_reach or (
            previous.definitions_the_index_cannot_reach
        ):
            return CheckOutcome.skipped(
                definition, SkipReason.PREVIOUS_RELEASE_UNAVAILABLE
            )
        return CheckOutcome.skipped(definition, SkipReason.CONDITION_NOT_APPLICABLE)
    document = _changelog(context) or {}
    recorded = _recorded_symbols(document)
    uncovered = [(name, how) for name, how in delta if name not in recorded]
    if uncovered:
        return CheckOutcome.failed(
            definition,
            [
                Violation.for_check(
                    definition,
                    f"api_index {how} {name!r} and no changelog entry names it",
                    location=FILE_CHANGELOG,
                )
                for name, how in uncovered
            ],
            population=len(delta),
        )
    return CheckOutcome.passed(definition)


def _measured_delta(
    current: dict[str, JsonObject], previous: dict[str, JsonObject]
) -> list[tuple[str, str]]:
    """Every interface added, removed or changed between two api_indexes.

    The third case is the point. A set difference on names reports the
    first two and is blind to a symbol that keeps its name while its
    type, parameters or return change — so a release could rewrite every
    signature it ships, say nothing in its changelog, and pass a MUST.

    Args:
        current: This release's api_index, by name.
        previous: The prior release's api_index, by name.

    Returns:
        (name, what happened) pairs, ordered by name so a report reads
        the same twice. The verb is the violation's own wording.
    """
    changed = [
        (name, "changed the shape of")
        for name in current.keys() & previous.keys()
        if _shape(current[name]) != _shape(previous[name])
    ]
    gained = [(name, "gained") for name in current.keys() - previous.keys()]
    lost = [(name, "lost") for name in previous.keys() - current.keys()]
    return sorted(gained + lost + changed)


def _recorded_symbols(document: dict) -> set[str]:
    """Every symbol path the newest release's entries name.

    Args:
        document: The parsed changelog.

    Returns:
        The union of `symbols` and `symbol` values across entry lists.
    """
    recorded: set[str] = set()
    releases = document.get(FIELD_RELEASES) or []
    for release in releases[:1]:
        for section in CURRENT_SIDE + PREVIOUS_SIDE:
            for entry in release.get(section) or []:
                if isinstance(entry, dict):
                    recorded.update(entry.get(FIELD_SYMBOLS) or [])
                    if entry.get(FIELD_SYMBOL):
                        recorded.add(str(entry[FIELD_SYMBOL]))
    return recorded


def check_dangling_claim(
    context: WheelContext, definition: CheckDefinition
) -> CheckOutcome:
    """MIRI-PY-044: every named symbol resolves where its section says.

    Args:
        context: The wheel under analysis.
        definition: The standard definition of this check.

    Returns:
        The check outcome; the previous-side clause is judged only when
        a previous release is supplied — without one, the current-side
        clauses still hold the document to account.
    """
    document = _changelog(context)
    if document is None:
        return CheckOutcome.skipped(definition, SkipReason.CONDITION_NOT_APPLICABLE)
    # Membership only: `_surface` carries each entry now, and `name not
    # in` reads its keys exactly as it read the old key set.
    current_surface: dict[str, JsonObject] = _surface(context) or {}
    previous = context.previous_wheel
    previous_surface = _surface(previous) if previous is not None else None
    violations: list[Violation] = []
    releases = document.get(FIELD_RELEASES) or []
    for release in releases[:1]:
        for section in CURRENT_SIDE:
            for name in _section_symbols(release, section):
                if name not in current_surface:
                    violations.append(
                        Violation.for_check(
                            definition,
                            f"{section} names {name!r}, absent from this "
                            "release's api_index",
                            location=FILE_CHANGELOG,
                        )
                    )
        for section in PREVIOUS_SIDE:
            for name in _section_symbols(release, section):
                if previous_surface is not None and name not in previous_surface:
                    violations.append(
                        Violation.for_check(
                            definition,
                            f"{section} names {name!r}, absent from the "
                            "previous release's api_index",
                            location=FILE_CHANGELOG,
                        )
                    )
    if violations:
        return CheckOutcome.failed(definition, violations)
    return CheckOutcome.passed(definition)


def _section_symbols(release: dict, section: str) -> list[str]:
    """The symbol paths one entry list names.

    Args:
        release: One release object.
        section: The entry list name.

    Returns:
        The named paths.
    """
    names: list[str] = []
    for entry in release.get(section) or []:
        if isinstance(entry, dict):
            names.extend(str(name) for name in entry.get(FIELD_SYMBOLS) or [])
            if entry.get(FIELD_SYMBOL):
                names.append(str(entry[FIELD_SYMBOL]))
    return names
