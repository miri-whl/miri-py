"""Shared helpers for the check implementations.

Severity always comes from the standard definition; implementations decide
only pass/fail/skip and count violations in the definition's violation_unit.
"""

from __future__ import annotations

import json
from collections.abc import Callable, Sequence
from functools import cached_property
from importlib import resources
from typing import Final
from urllib.parse import urlparse

import jsonschema
from packaging.version import InvalidVersion, Version
from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    JsonValue,
    ValidationError,
    field_validator,
)

from ....core.json_types import JsonObject
from ..constants import FILE_LIFECYCLE
from ..context import METADATA_SCHEMAS, WheelContext
from ..findings import CheckOutcome, Violation
from ..models import CheckDefinition

CheckImpl = Callable[[WheelContext, CheckDefinition], CheckOutcome]

_SCHEMAS_PACKAGE: Final[str] = "miri_py.schemas"


def _load_metadata_schema(schema_filename: str) -> JsonObject:
    """Load one vendored agent-metadata JSON Schema.

    Args:
        schema_filename: Schema file name in the miri_py.schemas package.

    Returns:
        The parsed schema document.
    """
    schema_text = (resources.files(_SCHEMAS_PACKAGE) / schema_filename).read_text()
    document: JsonValue = json.loads(schema_text)
    if not isinstance(document, dict):
        raise ValueError(f"{schema_filename} does not contain a JSON object")
    return document


def _single_violation(
    definition: CheckDefinition, context: WheelContext, problems: list[str]
) -> CheckOutcome:
    """Fail with ONE violation for per-artifact violation units.

    Args:
        definition: The failing check.
        context: The wheel under analysis (used for the location).
        problems: Individual findings, joined into the single violation.

    Returns:
        A failed outcome with exactly one violation.
    """
    return CheckOutcome.failed(
        definition,
        [
            Violation.for_check(
                definition, "; ".join(problems), location=context.wheel_path.name
            )
        ],
    )


def _schema_check(
    context: WheelContext,
    definition: CheckDefinition,
    basename: str,
    required: bool,
) -> CheckOutcome:
    """Shared present-and-valid logic for the agent-metadata documents.

    Args:
        context: The wheel under analysis.
        definition: The check being evaluated.
        basename: The document basename to look up and validate.
        required: Whether absence is a failure (vs a pass).

    Returns:
        The outcome, with one violation per schema error when invalid.
    """
    document, parse_error = context.agent_metadata_json(basename)
    if parse_error is not None:
        return CheckOutcome.failed(
            definition,
            [Violation.for_check(definition, parse_error, location=basename)],
        )
    if document is None:
        if required:
            return CheckOutcome.failed(
                definition,
                [
                    Violation.for_check(
                        definition, f"{basename} missing", location=basename
                    )
                ],
            )
        return CheckOutcome.passed(definition)
    schema = _load_metadata_schema(METADATA_SCHEMAS[basename])
    validator = jsonschema.Draft7Validator(schema)
    violations = [
        Violation.for_check(
            definition,
            error.message,
            location=f"{basename}:{'/'.join(str(part) for part in error.absolute_path)}",
        )
        for error in validator.iter_errors(document)
    ]
    if violations:
        return CheckOutcome.failed(definition, violations)
    return CheckOutcome.passed(definition)


def _is_wellformed_url(value: str) -> bool:
    """Whether a string is a well-formed http(s) URL.

    Args:
        value: The candidate URL.

    Returns:
        True for http/https URLs with a host ("reachable-by-construction"
        per the lifecycle spec — never probed live).
    """
    parsed = urlparse(value)
    return parsed.scheme in ("http", "https") and bool(parsed.netloc)


class LifecycleIdentity(BaseModel):
    """The `identity` block of lifecycle.json.

    Attributes:
        purl: The package URL the wheel claims.
        distribution: `private` or the public default.
        registry: Where the wheel says it is published.
    """

    model_config = ConfigDict(frozen=True, extra="allow")

    purl: str = ""
    distribution: str = ""
    registry: str = ""


class AdvisorySource(BaseModel):
    """One entry of `advisory_sources`, as a reader sees it.

    Deliberately looser than
    `core.generation.lifecycle.AdvisorySource`, which the builder uses:
    `type` is a free string here so a check can *report* a type outside
    the schema's enum, which a model that enforced the enum would refuse
    to load at all.

    `path` used to be declared beside `url`, and `location()` fell back
    to it. No schema-valid document can carry it — `lifecycle-v1.json`
    sets `additionalProperties: false` on this block and lists only
    `type`, `ecosystem`, `url` and `authoritative`, with `url`
    required. The field came from reading MIRI-PY-018's phrase "a
    well-formed URL or path" as two fields, when it describes what the
    single `url` may contain: for `osv-local`, a local path.

    Worse than dead: a malformed entry carrying `path` and no `url` used
    to satisfy the "no url or path" test through the fallback, so the
    one entry the check should have flagged looked located.

    Attributes:
        type: Which kind of source this is, as written.
        url: Where it lives. For `osv-local`, a local path.
    """

    model_config = ConfigDict(frozen=True, extra="allow")

    type: str = ""
    url: str = ""

    def location(self) -> str:
        """Where this source says it is.

        Returns:
            The url, which for `osv-local` carries a path, or an empty
            string when the entry names nowhere.
        """
        return self.url


class UpdateCheck(BaseModel):
    """The `update_check` block.

    Attributes:
        type: How updates are checked for.
        url: The endpoint, when the type needs one.
    """

    model_config = ConfigDict(frozen=True, extra="allow")

    type: str = ""
    url: str = ""


class SupportBlock(BaseModel):
    """The `support` block.

    Attributes:
        status: Where in its life the package is.
        replacement: What supersedes it, for the statuses that need one.
        security_policy: Where the security policy is published.
    """

    model_config = ConfigDict(frozen=True, extra="allow")

    status: str = ""
    replacement: str = ""
    security_policy: str = ""


# A `from_version` whose last segment is a wildcard names a release line
# rather than one release: `2.0.x` matches every published `2.0.*`. The
# schema's own pattern is `^\d+\.\d+(\.\d+|\.[x*])?$`, so BOTH
# spellings are conforming. This listed only `x`, while the builder that
# writes these documents strips both — so a wheel shipping a
# schema-valid `from_version: "2.0.*"` was read as an exact version,
# matched no published release, and failed MIRI-PY-009 for a document
# the standard permits.
LINE_WILDCARDS: Final[tuple[str, ...]] = ("x", "*")

# An archive member path, and the key MIRI-PY-038 tests for.
PATH_SEPARATOR: Final[str] = "/"
PLACEHOLDERS_FIELD: Final[str] = "placeholders"

# PEP 691 names the release list on a simple-index project page.
VERSIONS_FIELD: Final[str] = "versions"

# The two VEX formats this linter recognises, and the key a
# document carries when it is neither but still carries claims.
OPENVEX_CONTEXT_MARKER: Final[str] = "openvex"
CYCLONEDX_FORMAT_MARKER: Final[str] = "CycloneDX"
STATEMENTS_FIELD: Final[str] = "statements"


class PackageVersion(BaseModel):
    """A version string that may or may not be PEP 440.

    Four places wrote `try: Version(raw) except InvalidVersion:` with a
    different fallback each time, and MIRI-PY-009 wrote it twice inside
    one function — once to order releases and once to compare a guide's
    `to_version` against the wheel's. Parsing is the same question every
    time; what differs is what an unparsable version means, and that is
    the caller's to decide from `is_parsable`.

    Attributes:
        raw: The version exactly as it was declared.
    """

    model_config = ConfigDict(frozen=True)

    raw: str = ""

    @cached_property
    def parsed(self) -> Version | None:
        """This version as PEP 440 reads it.

        Returns:
            The parsed version, or None when the string is not PEP 440.
        """
        try:
            return Version(self.raw)
        except InvalidVersion:
            return None

    @property
    def is_parsable(self) -> bool:
        """Whether PEP 440 can read this version.

        Returns:
            True when it parses.
        """
        return self.parsed is not None

    def same_release_as(self, other: PackageVersion) -> bool:
        """Whether two declared versions name the same release.

        Args:
            other: The version to compare against.

        Returns:
            True when both parse and compare equal — so `1.0` and
            `1.0.0` are the same release — or, when either does not
            parse, when the raw strings are identical.
        """
        if self.parsed is not None and other.parsed is not None:
            return self.parsed == other.parsed
        return self.raw == other.raw

    def precedes(self, other: PackageVersion) -> bool:
        """Whether this release came before another.

        Args:
            other: The version to compare against.

        Returns:
            True when both parse and this one is lower. An unparsable
            version on either side is treated as preceding: the caller
            asking is looking for prior releases, and a version it
            cannot order is one it cannot rule out.
        """
        if self.parsed is None or other.parsed is None:
            return True
        return self.parsed < other.parsed


class VexDocument(BaseModel):
    """A VEX document served at a publisher's declared `vex` URL.

    Two formats are recognised, so the check read three keys off the
    raw body with three different guards: `@context` for OpenVEX,
    `bomFormat` for CycloneDX, and a bare `"statements" in body`. All
    three are somebody else's vocabulary, which is the argument for
    naming them once here rather than at the call site.

    Attributes:
        context: OpenVEX's `@context` URL.
        bom_format: CycloneDX's `bomFormat` marker.
        statements: OpenVEX's statement list, read only for presence.
    """

    model_config = ConfigDict(frozen=True, extra="ignore", populate_by_name=True)

    context: JsonValue = Field(default=None, alias="@context")
    bom_format: JsonValue = Field(default=None, alias="bomFormat")
    statements: JsonValue = Field(default=None)

    @classmethod
    def of(cls, body: JsonValue) -> VexDocument:
        """One served document, whatever shape it turned out to be.

        Args:
            body: The decoded response body.

        Returns:
            The document; one that is not an object recognises as
            neither format.
        """
        try:
            return cls.model_validate(body)
        except ValidationError:
            return cls()

    def is_openvex(self) -> bool:
        """Whether this document declares the OpenVEX context.

        Returns:
            True when `@context` names openvex, case-insensitively.
        """
        return OPENVEX_CONTEXT_MARKER in str(self.context or "").lower()

    def is_cyclonedx(self) -> bool:
        """Whether this document declares the CycloneDX BOM format.

        Returns:
            True when `bomFormat` is the CycloneDX marker.
        """
        return self.bom_format == CYCLONEDX_FORMAT_MARKER

    def is_recognisable(self) -> bool:
        """Whether this is a VEX document in either known format.

        Returns:
            True for OpenVEX, CycloneDX, or any document carrying a
            `statements` key — the third being the loose check the
            standard allows for a format neither marker names.
        """
        return (
            self.is_openvex()
            or self.is_cyclonedx()
            or STATEMENTS_FIELD in self.model_fields_set
        )


class SimpleIndexResponse(BaseModel):
    """A PEP 691 simple-index project page, as this linter reads it.

    Attributes:
        versions: The versions the index lists, exactly as declared.
    """

    model_config = ConfigDict(frozen=True, extra="ignore")

    versions: list[JsonValue] = Field(default_factory=list)

    @classmethod
    def of(cls, body: JsonValue) -> SimpleIndexResponse | None:
        """One index response, when it is one.

        Args:
            body: The decoded response body.

        Returns:
            The response, or None when the document is not an object or
            declares `versions` as something other than a list — which
            the caller reports as an unqueryable index rather than as a
            project with no releases. The two are different answers and
            collapsing them would turn "could not check" into "first
            release" for MIRI-PY-009.
        """
        if not isinstance(body, dict) or not isinstance(body.get(VERSIONS_FIELD), list):
            return None
        try:
            return cls.model_validate(body)
        except ValidationError:
            return None

    def declared_versions(self) -> tuple[str, ...]:
        """The versions this page lists.

        Returns:
            Each version as the index spelled it.
        """
        return tuple(str(version) for version in self.versions)


class PublishedVersions(BaseModel):
    """What the declared registry reports for a project.

    Attributes:
        versions: Every version the index lists, as declared.
    """

    model_config = ConfigDict(frozen=True)

    versions: tuple[str, ...] = ()

    def priors_of(self, release: str) -> tuple[str, ...]:
        """The published releases that came before one version.

        Was a comprehension that called its parse helper three times per
        candidate — once for the None test and twice more inside the
        comparison — which is also why it needed a `type: ignore` to
        compare something the type checker could still see as None.

        Args:
            release: The version being released, as declared.

        Returns:
            Every published version that is not this release and does
            not come after it.
        """
        current = PackageVersion(raw=release)
        if not release:
            return tuple(self.versions)
        return tuple(
            published
            for published in self.versions
            if published != release and PackageVersion(raw=published).precedes(current)
        )

    def is_first_release(self, release: str) -> bool:
        """Whether nothing was published before this version.

        Args:
            release: The version being released.

        Returns:
            True when the index reports no prior release, which is what
            makes a missing migration guide not applicable rather than
            a failure.
        """
        return not self.priors_of(release)


class MigrationVersions(BaseModel):
    """The version pair of a publisher's migration-guide.json.

    Read as `str(document.get("to_version") or "")` and its twin, which
    is the one place MIRI-PY-010 decides whether a guide describes the
    release it shipped with. `extra="allow"`: the check reads two fields
    of a document the schema check has already validated in full.

    Attributes:
        from_version: The release the guide migrates from. A trailing
            `.x` names a release line rather than one version.
        to_version: The release the guide migrates to.
    """

    model_config = ConfigDict(frozen=True, extra="allow")

    from_version: str = ""
    to_version: str = ""

    def line_prefix(self) -> str:
        """The prefix a `2.0.x` or `2.0.*` `from_version` matches on.

        Returns:
            The prefix to match published versions against, or "" when
            `from_version` names one exact version rather than a line.
        """
        for wildcard in LINE_WILDCARDS:
            if self.from_version.endswith(f".{wildcard}"):
                return self.from_version[: -len(wildcard)]
        return ""

    def names_a_published_version(self, published: Sequence[str]) -> bool:
        """Whether `from_version` names something that was released.

        Args:
            published: The versions the index reports for the package.

        Returns:
            True when an exact `from_version` is among them, or when a
            release line has any published member.
        """
        prefix = self.line_prefix()
        if prefix:
            return any(version.startswith(prefix) for version in published)
        return any(version == self.from_version for version in published)

    def describes_release(self, release: str) -> bool:
        """Whether `to_version` names the release that shipped the guide.

        Args:
            release: The wheel's declared version.

        Returns:
            True when the two name the same release. A `to_version` the
            guide omits is not a mismatch — `MIRI-PY-009`'s schema check
            answers a missing field, and this answers a wrong one.
        """
        if not self.to_version or not release:
            return True
        return PackageVersion(raw=self.to_version).same_release_as(
            PackageVersion(raw=release)
        )


class TemplateEntry(BaseModel):
    """One entry of a publisher's templates-index.json.

    Attributes:
        file: The template file this entry indexes, as declared.
        placeholders: What the template asks the caller to fill in.
            Left optional so that "declared but empty" and "not declared
            at all" stay distinguishable — MIRI-PY-038 fires on the
            second, and reading the key with a default would have
            collapsed them.
    """

    model_config = ConfigDict(frozen=True, extra="allow")

    file: str = ""
    placeholders: JsonValue = Field(default=None)

    def basename(self) -> str:
        """The file this entry names, without its directories.

        Returns:
            The basename, or "" when the entry names no file.
        """
        return self.file.rsplit(PATH_SEPARATOR, 1)[-1]

    def declares_placeholders(self) -> bool:
        """Whether the entry documents its placeholders at all.

        Returns:
            True when the key is present, whatever it carries.
        """
        return PLACEHOLDERS_FIELD in self.model_fields_set


class TemplatesIndex(BaseModel):
    """A publisher's templates-index.json, as MIRI-PY-038 reads it.

    Attributes:
        templates: The indexed template entries.
    """

    model_config = ConfigDict(frozen=True, extra="allow")

    templates: tuple[TemplateEntry, ...] = ()

    @field_validator("templates", mode="before")
    @classmethod
    def _drop_entries_that_are_not_objects(cls, value: JsonValue) -> JsonValue:
        """Skip a malformed entry rather than discard the whole index.

        The loop this replaces did `if not isinstance(entry, dict):
        continue`, so one junk element cost that element and nothing
        else. Validating the tuple strictly would have failed the whole
        document and stopped checking every valid entry beside it — a
        malformed entry silently turning a check off is the shape this
        cleanup exists to remove, not to introduce.

        Args:
            value: The raw `templates` value.

        Returns:
            Only the entries that are objects, or the value untouched
            when it is not a list at all.
        """
        if not isinstance(value, list):
            return value
        return [entry for entry in value if isinstance(entry, dict)]

    @classmethod
    def of(cls, document: JsonValue) -> TemplatesIndex:
        """One parsed index, or an empty one.

        Args:
            document: The parsed document, of whatever shape it is.

        Returns:
            The index. A document that is not the shape claimed indexes
            nothing, which is what the `isinstance` guards around the
            two string keys this replaces decided one key at a time.
        """
        try:
            return cls.model_validate(document)
        except ValidationError:
            return cls()


class LifecycleDocument(BaseModel):
    """agent-metadata/lifecycle.json, as the checks read it.

    Every block here was reached through `.get(name, {}).get(field, "")`
    chains — `document.get("identity", {}).get(FIELD_PURL, "")` and eight
    more like it across four check modules. The document's shape is
    fixed by the standard's own schema, so none of those reads needed to
    be untyped.

    `extra="allow"` throughout: the checks read a slice, and a document
    carrying more than the slice is not thereby invalid.

    Attributes:
        identity: What the wheel claims to be.
        advisory_sources: Where security advisories are published.
        update_check: How a consumer learns about new releases.
        support: The package's lifecycle status.
        vex: Where the VEX document is published, when one is.
    """

    model_config = ConfigDict(frozen=True, extra="allow")

    identity: LifecycleIdentity = Field(default_factory=LifecycleIdentity)
    advisory_sources: tuple[AdvisorySource, ...] = ()
    update_check: UpdateCheck = Field(default_factory=UpdateCheck)
    support: SupportBlock = Field(default_factory=SupportBlock)
    vex: str = ""


def _lifecycle_document(context: WheelContext) -> LifecycleDocument | None:
    """The parsed lifecycle.json document, when present and parseable.

    Args:
        context: The wheel under analysis.

    Returns:
        The parsed document, or None when absent or malformed.
    """
    document, _error = context.agent_metadata_json(FILE_LIFECYCLE)
    if not isinstance(document, dict):
        return None
    try:
        return LifecycleDocument.model_validate(document)
    except ValidationError:
        # A document whose blocks are the wrong shape is as unusable as
        # one that would not parse, and the callers already handle None.
        return None


DISTRIBUTION_PRIVATE: Final[str] = "private"
DEFAULT_REGISTRY_BASE: Final[str] = "https://pypi.org"


def _declared_identity(context: WheelContext) -> LifecycleIdentity:
    """The lifecycle.json identity block, or an empty dict.

    Args:
        context: The wheel under analysis.

    Returns:
        The identity object ({} when lifecycle.json or the block is absent).
    """
    document = _lifecycle_document(context)
    return document.identity if document else LifecycleIdentity()


def _declared_registry_base(context: WheelContext) -> str:
    """Base URL of the registry the wheel declares itself published to.

    Network checks must consult `identity.registry` rather than assuming
    pypi.org; when no registry is declared the public default applies.

    Args:
        context: The wheel under analysis.

    Returns:
        scheme://host of the declared registry, or the PyPI default.
    """
    registry = _declared_identity(context).registry
    parsed = urlparse(registry)
    if parsed.scheme in ("http", "https") and parsed.netloc:
        return f"{parsed.scheme}://{parsed.netloc}"
    return DEFAULT_REGISTRY_BASE
