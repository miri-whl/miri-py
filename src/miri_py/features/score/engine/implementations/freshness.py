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
from pydantic import Field

from miri_framework.documents import (
    CURRENT_SIDE,
    PREVIOUS_SIDE,
    ApiEntry,
    ChangelogSection,
    Nesting,
)
from miri_framework.engine.findings import CheckOutcome, SkipReason, Violation
from miri_framework.engine.models import CheckDefinition
from miri_framework.foreign import Foreign
from miri_framework.json_types import JsonObject
from miri_py.constants.files import ProjectDirectory
from miri_py.constants.metadata import SurfaceCoverage

from ..constants import FILE_CHANGELOG, QUALIFIED_NAME_SEPARATOR
from ..context import WheelContext
from ._surface_gap import undescribed_definitions
from .history import _absent_prior_release

SCHEMA_CHANGELOG: Final[str] = "changelog-v1.json"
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
#: What a nested method carries its signature in: `params` is the schema's name.
METHOD_SHAPE_FIELDS: Final[tuple[str, ...]] = ("params", "parameters", "returns")


class EntryShape(Foreign):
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

    `key_methods` and `members` are walked, because what hangs off an
    entry is part of its interface. A class that loses a method and a
    module that loses a member both change what a consumer can call, and
    neither moves a top-level field: comparing only those, a release
    could delete every method it ships and leave an empty delta. Measured
    on a test SDK that dropped `Client.from_env` — MIRI-PY-030 and 043
    both reported `condition_not_applicable`, which says the release
    changed nothing.

    Attributes:
        key_methods: A class's methods, by name.
        members: A module's public names, by name.
    """

    key_methods: dict[str, EntryShape] = Field(default_factory=dict)
    members: dict[str, EntryShape] = Field(default_factory=dict)

    def compared(self) -> JsonObject:
        """What two releases' entries are compared by.

        Returns:
            Only the shape-bearing keys the entry actually carries.
        """
        shape = self._given(SHAPE_FIELDS)
        nestings = (
            (Nesting.KEY_METHODS, self.key_methods),
            (Nesting.MEMBERS, self.members),
        )
        for nesting, children in nestings:
            if not self.gave(nesting) or self.misread(nesting):
                continue
            shape[nesting] = self._compared_children(nesting, children)
        return shape

    def _compared_children(
        self, nesting: Nesting, children: dict[str, EntryShape]
    ) -> JsonObject:
        """The shape of everything under one nesting.

        Args:
            nesting: Which key.
            children: The entries that read under it.

        Returns:
            Each name with its signature-bearing fields, so a reworded
            method `purpose` still reads as no change; one that isn't an
            object, as written.
        """
        compared: JsonObject = {
            name: child._given(METHOD_SHAPE_FIELDS) | child.compared()
            for name, child in children.items()
        }
        as_written: JsonObject = {
            item.key: item.value
            for item in self.dropped(nesting)
            if item.key is not None
        }
        return compared | as_written

    def _given(self, fields: tuple[str, ...]) -> JsonObject:
        """Some of the entry's fields, as written.

        Args:
            fields: Which ones.

        Returns:
            Those the entry gives; null is a value, absent is not.
        """
        return {field: self.written(field) for field in fields if self.gave(field)}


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
        Each entry by name as written, or None when the manifest or its
        index is unreadable.
    """
    manifest = context.shipped.manifest
    if manifest is None or not manifest.has_index():
        return None
    surface: dict[str, JsonObject] = {}
    for name, entry in manifest.entries():
        surface[name] = _as_written(entry)
        if entry is None:
            continue
        # Methods are flattened in under `Class.method`, so a method
        # that disappears or changes shape is a delta like any other.
        # Reading only the top level meant the standard's own example
        # for this check — removing `Client.legacy_fetch` — produced no
        # delta at all.
        for method, detail in entry.children(Nesting.METHODS):
            surface[f"{name}{QUALIFIED_NAME_SEPARATOR}{method}"] = _as_written(detail)
    return surface


def _as_written(entry: ApiEntry | None) -> JsonObject:
    """One entry's object as the wheel wrote it, for the shape comparison.

    Args:
        entry: The entry; None when it isn't an object.

    Returns:
        The object; an empty one for an entry that isn't one, so a
        malformed index compares equal to itself rather than raising.
    """
    return {} if entry is None else entry.as_written()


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
    _document, parse_error = context.agent_metadata_json(FILE_CHANGELOG)
    if parse_error is not None:
        return CheckOutcome.failed(
            definition,
            [Violation.for_check(definition, parse_error, location=FILE_CHANGELOG)],
        )
    changelog = context.shipped.changelog
    if changelog is None:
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
    validator = jsonschema.Draft7Validator(schema)
    errors = sorted(validator.iter_errors(changelog.as_written()), key=str)
    if errors:
        return CheckOutcome.failed(
            definition,
            [
                Violation.for_check(
                    definition, errors[0].message, location=FILE_CHANGELOG
                )
            ],
        )
    # The schema holds: every release is an object with a string version.
    versions = []
    for release in changelog.releases:
        try:
            versions.append(Version(release.version or ""))
        except InvalidVersion:
            return CheckOutcome.failed(
                definition,
                [
                    Violation.for_check(
                        definition,
                        f"release version {release.version!r} "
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
    changelog = context.shipped.changelog
    if changelog is None:
        return CheckOutcome.skipped(definition, SkipReason.CONDITION_NOT_APPLICABLE)
    newest_release = changelog.newest()
    if newest_release is None:
        return CheckOutcome.failed(
            definition,
            [
                Violation.for_check(
                    definition,
                    "releases[0] is missing or not an object, so no release "
                    "describes this one",
                    location=FILE_CHANGELOG,
                )
            ],
        )
    written = newest_release.misread_version()
    if written is not None:
        return CheckOutcome.failed(
            definition,
            [
                Violation.for_check(
                    definition,
                    f"releases[0].version {written!r} is not a string",
                    location=FILE_CHANGELOG,
                )
            ],
        )
    newest = newest_release.version or ""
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


def _settles_the_condition(context: WheelContext) -> bool:
    """Whether an empty delta over this wheel means nothing changed.

    MIRI-PY-043 names three cases and only the second settles anything:

    1. `surface_coverage` is `declared`. The index describes a
       producer-declared subset, so an empty delta cannot be told apart
       from a change in the part never indexed.
    2. The index is claimed complete, every source file in the package
       parsed, no name collided, and every public definition is reached
       by an entry. An empty delta settles it.
    3. A collision, a definition no entry reaches, or a file that could
       not be read. Under bare-name keying a removal inside the collided
       part produces an empty delta, and a definition the index never
       reached can come or go without any key moving, so it settles
       nothing.

    The reach limb arrived in standard 0.11.0, from the `surface-gap`
    arm of golden P13: a wheel shipping a public `render()` with no
    entry was excluded here until then. It is the same walk as
    MIRI-PY-036's reverse clause, module `members` and class
    `key_methods` included, so the two checks count one population.

    The test is a pure function of the artifact and needs no declared
    capability: a wheel carries its own sources. It is deliberately not
    tied to MIRI-PY-036, which declares `execution` for the discovery
    functions it also calls, so a linter that declines to execute code
    can still settle this.

    Args:
        context: One wheel.

    Returns:
        True only in case 2.
    """
    manifest = context.shipped.manifest
    if manifest is not None and manifest.surface_coverage == SurfaceCoverage.DECLARED:
        return False
    surface = context.public_surface
    if not surface.fully_read or surface.shadowed_count:
        return False
    return manifest is None or not undescribed_definitions(context, manifest)


def _empty_delta_outcome(
    context: WheelContext, previous: WheelContext, definition: CheckDefinition
) -> CheckOutcome:
    """What an empty delta means, which is not always "nothing changed".

    `check-v3`: "if whether it applies cannot be settled the check is
    FORFEITED, because an unsettled condition is ignorance rather than
    scope." Both releases have to settle it, because the delta is
    measured across the pair.

    Args:
        context: This release.
        previous: The release it is compared against.
        definition: The standard definition of MIRI-PY-043.

    Returns:
        An exclusion where the comparison was meaningful and found
        nothing, and a forfeit where it could not have found anything.
    """
    if _settles_the_condition(context) and _settles_the_condition(previous):
        return CheckOutcome.skipped(definition, SkipReason.CONDITION_NOT_APPLICABLE)
    # Not PREVIOUS_RELEASE_UNAVAILABLE, which this reported until
    # 0.8.0 opened the set: the previous release was supplied and was
    # readable, and saying it was unavailable sent a reader to look for
    # a flag that would have changed nothing.
    return CheckOutcome.skipped(definition, SkipReason.COMPARISON_NOT_POSSIBLE)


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
        # The release WAS supplied and WAS readable; it simply carries
        # no api_index to compare against — a pre-Miri predecessor, or
        # one whose metadata was stripped. Reporting it as unavailable
        # states something false and sends a reader to `--previous-
        # release`, which they already passed (miri-py #33). 0.8.0
        # opened the skip-reason set for exactly this.
        return CheckOutcome.skipped(definition, SkipReason.COMPARISON_NOT_POSSIBLE)
    delta = _measured_delta(current_surface, previous_surface)
    if not delta:
        return _empty_delta_outcome(context, previous, definition)
    changelog = context.shipped.changelog
    newest = changelog.newest() if changelog else None
    # Every symbol the newest release's entries name, in any section.
    recorded = newest.all_names() if newest else set()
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
        if EntryShape.model_validate(current[name]).compared()
        != EntryShape.model_validate(previous[name]).compared()
    ]
    gained = [(name, "gained") for name in current.keys() - previous.keys()]
    lost = [(name, "lost") for name in previous.keys() - current.keys()]
    return sorted(gained + lost + changed)


def _qualified_surface(context: WheelContext) -> set[str] | None:
    """Every name a changelog may legitimately refer to.

    Args:
        context: The wheel to read.

    Returns:
        Top-level keys plus every nested method and member, qualified;
        None when the manifest is unreadable.
    """
    manifest = context.shipped.manifest
    if manifest is None or not manifest.has_index():
        return None
    return manifest.qualified_names()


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
    changelog = context.shipped.changelog
    if changelog is None:
        return CheckOutcome.skipped(definition, SkipReason.CONDITION_NOT_APPLICABLE)
    # Resolved against the QUALIFIED names, which is the vocabulary
    # MIRI-PY-030 reports a removal in: it names `Client.from_env`, and
    # a changelog recording exactly that was then reported here as
    # naming a symbol absent from the index. The three checks that read
    # a changelog have to agree on what a symbol path is, or satisfying
    # one breaks another.
    current_surface = _qualified_surface(context) or set()
    previous = context.previous_wheel
    previous_surface = _qualified_surface(previous) if previous is not None else None
    release = changelog.newest()
    if release is None:
        return CheckOutcome.passed(definition)
    violations = [
        Violation.for_check(
            definition,
            f"{section} names {name!r}, absent from this release's api_index",
            location=FILE_CHANGELOG,
        )
        for section in CURRENT_SIDE
        for name in release.names(section)
        if name not in current_surface
    ]
    if previous_surface is not None:
        violations.extend(
            Violation.for_check(
                definition,
                f"{section} names {name!r}, absent from the previous release's "
                "api_index",
                location=FILE_CHANGELOG,
            )
            for section in PREVIOUS_SIDE
            for name in release.names(section)
            if name not in previous_surface
        )
    # A number or an object where a name belongs resolves nowhere: it is
    # a dangling claim on either side, whether or not a previous release
    # was supplied.
    violations.extend(
        Violation.for_check(
            definition,
            f"{section} gives {value!r} where a symbol name belongs",
            location=FILE_CHANGELOG,
        )
        for section in ChangelogSection
        for value in release.not_names(section)
    )
    if violations:
        return CheckOutcome.failed(definition, violations)
    return CheckOutcome.passed(definition)
