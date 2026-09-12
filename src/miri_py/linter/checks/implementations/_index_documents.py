"""Index and version documents a check reads from a package index.

Split out of `_shared.py`, which crossed the project's ~700-line cap at
713. Nothing in this group referenced the lifecycle readers it sat
beside, and nothing there referenced this — the two clusters only
shared a file.

Re-exported from `_shared` so the ten sibling modules that import from
there keep working; a split is not a reason to touch ten call sites.
"""

from __future__ import annotations

from collections.abc import Sequence
from functools import cached_property
from typing import Final

from packaging.version import InvalidVersion, Version
from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    JsonValue,
    ValidationError,
)

# A `from_version` whose last segment is a wildcard names a release line
# rather than one release: `2.0.x` matches every published `2.0.*`. The
# schema's own pattern is `^\d+\.\d+(\.\d+|\.[x*])?$`, so BOTH
# spellings are conforming — a wheel shipping a schema-valid `2.0.*`
# used to be read as an exact version and fail MIRI-PY-009 for a
# document the standard permits.
LINE_WILDCARDS: Final[tuple[str, ...]] = ("x", "*")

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
