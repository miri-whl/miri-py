"""Rules for what a CLI says about its support and its advisory sources.

Each reads the subject's `--describe` once, through the subject, and judges
one block of it against the clauses the standard's check lists. A block the
document doesn't carry fails the rule that needs it. A document that
couldn't be read fails every rule here, as it does every rule that reads
`--describe`.
"""

from __future__ import annotations

import re
from typing import Final

import jsonschema
from pydantic import BaseModel, ConfigDict, Field

from ..artifact import ArtifactContext
from ..cli.describe import Distribution
from ..engine.families import standard_schema
from ..engine.findings import CheckOutcome
from ..engine.models import CheckDefinition
from ..json_types import JsonObject
from ..operators.cli_subject import DescribeReading
from ..operators.described import (
    GENERIC,
    AdvisorySource,
    Coverage,
    Identity,
    Support,
)
from .blocks import fail, judged
from .describe import LOCATION_DESCRIBE, subject_of

#: Where the standard keeps the support shape for each describe version.
DESCRIBE_V2_SCHEMA: Final[str] = "describe-v2.json"
LIFECYCLE_SCHEMA: Final[str] = "lifecycle-v1.json"

KEY_SUPPORT: Final[str] = "support"
KEY_STATUS: Final[str] = "status"
KEY_REPLACEMENT: Final[str] = "replacement"
KEY_TYPE: Final[str] = "type"
LOCATION_SUPPORT: Final[str] = "support"
LOCATION_SOURCES: Final[str] = "advisory_sources"
NOT_AN_ENTRY: Final[str] = "advisory_sources[{index}] is not an object"

#: A replacement that names a successor tool: the purl shape lifecycle-v1
#: gives `replacement`, where a version is optional.
REPLACEMENT_PURL: Final[re.Pattern[str]] = re.compile(r"^pkg:[a-z][a-z0-9.+-]*/\S+$")
#: A replacement that names the subcommand an absorbing CLI now offers:
#: the program and at least one command, as words a shell would split.
SUBCOMMAND_PATH: Final[re.Pattern[str]] = re.compile(
    r"^[A-Za-z0-9][\w.+-]*(?: [A-Za-z0-9][\w.+-]*)+$"
)

#: The OSV ecosystem each purl type is distributed in. A type not listed
#: here can't be judged, so the clause that needs it doesn't fire.
OSV_ECOSYSTEM: Final[dict[str, str]] = {
    "pypi": "PyPI",
    "npm": "npm",
    "golang": "Go",
    "cargo": "crates.io",
    "maven": "Maven",
    "gem": "RubyGems",
    "nuget": "NuGet",
    "composer": "Packagist",
    "hex": "Hex",
    "pub": "Pub",
    "hackage": "Hackage",
    "cran": "CRAN",
    "swift": "SwiftURL",
    "conan": "ConanCenter",
}
#: Purl types no OSV ecosystem indexes, so an authoritative source that
#: names any ecosystem can't reach the tool's records.
IN_NO_OSV_ECOSYSTEM: Final[frozenset[str]] = frozenset({GENERIC})
SHAPE_MISSING: Final[str] = "{schema} has no support shape where the judge looks"
NO_SUPPORT: Final[str] = "--describe carries no top-level support block"
BAD_STATUS: Final[str] = (
    "support.status is {status}, not one of active, maintenance, deprecated, eol"
)
BAD_SHAPE: Final[str] = "support{where}: {message} (the {schema} support shape)"
NO_SUCCESSOR: Final[str] = (
    "support.status is {status} and support.replacement names no successor"
)
BAD_SUCCESSOR: Final[str] = (
    "support.replacement {replacement!r} is neither a purl nor a subcommand "
    "path in an absorbing CLI"
)
NO_SOURCES: Final[str] = "--describe carries no advisory_sources, or the array is empty"
BAD_TYPE: Final[str] = (
    "advisory_sources[{index}].type is {type}, not one of osv, osv-internal, osv-local"
)
NO_URL: Final[str] = "advisory_sources[{index}] has no url"
NO_ECOSYSTEM: Final[str] = (
    "advisory_sources[{index}] is public OSV and names no ecosystem to scope the query"
)
NONE_AUTHORITATIVE: Final[str] = (
    "every advisory source is authoritative: false, which covers only the "
    "dependency tree, and advisory_coverage is not none"
)
NO_HUMAN_CHANNEL: Final[str] = (
    "advisory_coverage is none and support.security_policy is absent, so "
    "neither a machine channel nor a human one is named"
)
WRONG_ECOSYSTEM: Final[str] = (
    "advisory_sources[{index}] is authoritative for the tool but names ecosystem "
    "{ecosystem!r}, where a {purl_type} purl is {expected}"
)
IN_NO_ECOSYSTEM: Final[str] = "in no OSV ecosystem"
IN_ECOSYSTEM: Final[str] = "distributed in {ecosystem!r}"
PUBLIC_ONLY: Final[str] = (
    "distribution is private and no osv-internal or osv-local source is "
    "declared: public OSV has no records for a private tool"
)
PUBLIC_AUTHORITY: Final[str] = (
    "distribution is private and public OSV is the only source marked "
    "authoritative for the tool"
)


class SchemaSections(BaseModel):
    """The two places a standard schema keeps the support shape.

    Attributes:
        definitions: describe-v2's definitions.
        properties: lifecycle-v1's properties.
    """

    model_config = ConfigDict(frozen=True, extra="ignore")

    definitions: dict[str, JsonObject] = Field(default_factory=dict)
    properties: dict[str, JsonObject] = Field(default_factory=dict)


def support_shape(reading: DescribeReading) -> tuple[str, JsonObject]:
    """The support shape a document's version answers to.

    describe-v2 carries its own definition of the block, which accepts a
    subcommand path as `replacement`. lifecycle-v1's accepts only a purl.
    A v2 document answers to its own schema's shape, so a CLI absorbed
    into another can pass both the support check and the successor check;
    a v1 document answers to lifecycle-v1's.

    Args:
        reading: The subject's `--describe`.

    Returns:
        The schema's file name and the shape.
    """
    name = DESCRIBE_V2_SCHEMA if reading.is_v2 else LIFECYCLE_SCHEMA
    sections = SchemaSections.model_validate(standard_schema(name))
    shapes = sections.definitions if reading.is_v2 else sections.properties
    if KEY_SUPPORT not in shapes:
        raise KeyError(SHAPE_MISSING.format(schema=name))
    return name, shapes[KEY_SUPPORT]


def check_support_block(
    context: ArtifactContext, definition: CheckDefinition
) -> CheckOutcome:
    """The support block is present, with a status from the lifecycle vocabulary.

    Clauses: the block is missing; its status is missing or outside the
    vocabulary; or it fails the standard's support shape.

    Args:
        context: The subject, as the runner passes it.
        definition: The check.

    Returns:
        Failed with one violation per clause that fires; passed otherwise.
    """
    reading = subject_of(context).describe()
    declared = reading.blocks()
    if declared is None:
        return fail(definition, [reading.blocks_problem()], LOCATION_DESCRIBE)
    support = declared.support
    if support is None:
        return fail(definition, [NO_SUPPORT], LOCATION_SUPPORT)
    problems = []
    if support.status is None:
        problems.append(BAD_STATUS.format(status=repr(support.written(KEY_STATUS))))
    block = declared.written(KEY_SUPPORT)
    name, shape = support_shape(reading)
    validator = jsonschema.Draft7Validator(
        shape, format_checker=jsonschema.FormatChecker()
    )
    for error in sorted(validator.iter_errors(block), key=lambda e: list(e.path)):
        about_status = KEY_STATUS in error.path or KEY_STATUS in error.message
        if problems and about_status:
            continue
        where = "".join(f".{part}" for part in error.path)
        problems.append(
            BAD_SHAPE.format(where=where, message=error.message, schema=name)
        )
    return judged(definition, problems, LOCATION_SUPPORT)


def check_successor_named(
    context: ArtifactContext, definition: CheckDefinition
) -> CheckOutcome:
    """A deprecated or end-of-life tool names its successor.

    Clauses: the status is deprecated or eol and `replacement` is null or
    absent; or `replacement` is present and is neither a purl nor a
    subcommand path in an absorbing CLI. A missing support block fails the
    support check, not this one.

    Args:
        context: The subject, as the runner passes it.
        definition: The check.

    Returns:
        Failed when a clause fires; passed otherwise.
    """
    reading = subject_of(context).describe()
    declared = reading.blocks()
    if declared is None:
        return fail(definition, [reading.blocks_problem()], LOCATION_DESCRIBE)
    support = declared.support or Support()
    replacement = support.replacement
    written = support.written(KEY_REPLACEMENT)
    if support.misread(KEY_REPLACEMENT):
        problems = [BAD_SUCCESSOR.format(replacement=written)]
    elif support.has_ended() and replacement is None:
        problems = [NO_SUCCESSOR.format(status=support.status)]
    elif replacement is not None and not names_a_successor(replacement):
        problems = [BAD_SUCCESSOR.format(replacement=replacement)]
    else:
        problems = []
    return judged(definition, problems, LOCATION_SUPPORT)


def names_a_successor(replacement: str) -> bool:
    """Whether a replacement is a purl or an absorbing CLI's subcommand path.

    The path is judged by its shape alone: a program and at least one
    command, as words a shell would split. The judge can't run the other
    CLI to see that it offers the command, so a phrase of plain words
    passes too.

    Args:
        replacement: `support.replacement`, as declared.

    Returns:
        True for either shape.
    """
    return bool(
        REPLACEMENT_PURL.match(replacement) or SUBCOMMAND_PATH.match(replacement)
    )


def check_advisory_sources(
    context: ArtifactContext, definition: CheckDefinition
) -> CheckOutcome:
    """At least one valid advisory source, and one that covers the tool.

    Clauses: no sources; an entry's type outside the vocabulary or its url
    missing; public OSV without an ecosystem; no entry authoritative for
    the tool while `advisory_coverage` is not `none`; coverage `none`
    without a security policy; and an authoritative entry naming an
    ecosystem the tool's purl is not distributed in.

    Args:
        context: The subject, as the runner passes it.
        definition: The check.

    Returns:
        Failed with one violation per clause that fires; passed otherwise.
    """
    reading = subject_of(context).describe()
    declared = reading.blocks()
    if declared is None:
        return fail(definition, [reading.blocks_problem()], LOCATION_DESCRIBE)
    if not declared.advisory_sources and not declared.dropped(LOCATION_SOURCES):
        return fail(definition, [NO_SOURCES], LOCATION_SOURCES)
    entries = declared.indexed(LOCATION_SOURCES, declared.advisory_sources or ())
    problems = [
        NOT_AN_ENTRY.format(index=item.index)
        for item in declared.dropped(LOCATION_SOURCES)
    ]
    for index, entry in entries:
        problems.extend(_entry_problems(index, entry))
    none_declared = declared.advisory_coverage is Coverage.NONE
    if not none_declared and not any(entry.covers_the_tool() for _, entry in entries):
        problems.append(NONE_AUTHORITATIVE)
    support = declared.support or Support()
    if none_declared and not support.security_policy:
        problems.append(NO_HUMAN_CHANNEL)
    problems.extend(_ecosystem_problems(declared.identity, entries))
    return judged(definition, problems, LOCATION_SOURCES)


def _entry_problems(index: int, entry: AdvisorySource) -> list[str]:
    """What is wrong with one advisory source on its own.

    Args:
        index: Its position in the array.
        entry: The entry.

    Returns:
        A bad type, a missing url, and public OSV without an ecosystem.
    """
    problems = []
    if entry.type is None:
        problems.append(
            BAD_TYPE.format(index=index, type=repr(entry.written(KEY_TYPE)))
        )
    if not entry.url:
        problems.append(NO_URL.format(index=index))
    if entry.is_public_osv() and not entry.ecosystem:
        problems.append(NO_ECOSYSTEM.format(index=index))
    return problems


def _ecosystem_problems(
    identity: Identity, entries: list[tuple[int, AdvisorySource]]
) -> list[str]:
    """Authoritative entries naming an ecosystem the tool isn't in.

    Scoped to authoritative entries, as the standard scopes it: an entry
    that covers only the dependency tree rightly names the ecosystem the
    dependencies come from.

    Args:
        identity: The tool's identity.
        entries: The advisory sources, with their positions.

    Returns:
        One problem per such entry; none when the purl's type is one the
        judge has no ecosystem for.
    """
    purl_type = identity.purl_type()
    if purl_type in IN_NO_OSV_ECOSYSTEM:
        expected, said = None, IN_NO_ECOSYSTEM
    elif purl_type in OSV_ECOSYSTEM:
        expected = OSV_ECOSYSTEM[purl_type]
        said = IN_ECOSYSTEM.format(ecosystem=expected)
    else:
        return []
    return [
        WRONG_ECOSYSTEM.format(
            index=index, ecosystem=entry.ecosystem, purl_type=purl_type, expected=said
        )
        for index, entry in entries
        if entry.covers_the_tool() and entry.ecosystem and entry.ecosystem != expected
    ]


def check_private_source(
    context: ArtifactContext, definition: CheckDefinition
) -> CheckOutcome:
    """A private tool doesn't rely on public OSV alone.

    Applies to a tool whose `identity.distribution` is private; any other
    passes. Clauses: no osv-internal or osv-local entry; or public OSV is
    the only source marked authoritative for the tool.

    Args:
        context: The subject, as the runner passes it.
        definition: The check.

    Returns:
        Failed when a clause fires; passed otherwise.
    """
    reading = subject_of(context).describe()
    declared = reading.blocks()
    if declared is None:
        return fail(definition, [reading.blocks_problem()], LOCATION_DESCRIBE)
    if declared.identity.distribution is not Distribution.PRIVATE:
        return CheckOutcome.passed(definition)
    entries = declared.advisory_sources or ()
    problems = []
    if not any(entry.type is not None and entry.type.is_own() for entry in entries):
        problems.append(PUBLIC_ONLY)
    authorities = [entry for entry in entries if entry.covers_the_tool()]
    if authorities and all(entry.is_public_osv() for entry in authorities):
        problems.append(PUBLIC_AUTHORITY)
    return judged(definition, problems, LOCATION_SOURCES)
