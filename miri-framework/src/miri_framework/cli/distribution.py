"""Distribution shapes: what the section-5 lifecycle commands publish.

The wire models for `check-update` (release manifest + OSV advisory
joins, the closed urgency vocabulary, the tri-state payload of
MIRI-CLI-025/027/028), `changelog` (typed releases whose deprecations
come from the canonical record), and `version`. A product supplies its
own identity — distribution name, manifest URL, install hint — through
configuration; these shapes guarantee every miri-* tool publishes the
same documents.
"""

from __future__ import annotations

import io
import zipfile
from collections.abc import Sequence
from enum import StrEnum
from typing import Final

from packaging.version import InvalidVersion, Version
from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    JsonValue,
    ValidationError,
    field_serializer,
    field_validator,
)

from ..http import GITHUB_API_ROOT
from .deprecations import DeprecatedSurface

#: How a release tag spells its version: `v0.12.0` for 0.12.0.
TAG_PREFIX: Final[str] = "v"
#: The OSV range types whose events are versions this reads with
#: `packaging`; a GIT range names commits, which a version cannot match.
OSV_VERSION_RANGE_TYPES: Final[frozenset[str]] = frozenset({"SEMVER", "ECOSYSTEM"})
#: OSV's spelling of "every version from the start".
OSV_EARLIEST: Final[str] = "0"
OSV_RECORD_SUFFIX: Final[str] = ".json"
#: Bounds on an offline archive, which is a third party's zip: enough for
#: thousands of records, and no zip bomb gets further than this.
MAX_ARCHIVE_MEMBERS: Final[int] = 10_000
MAX_ARCHIVE_UNPACKED_BYTES: Final[int] = 16 * 1024 * 1024


class OsvRecord(BaseModel):
    """One advisory record in an OSV query response.

    Attributes:
        id: The advisory identifier, e.g. `GHSA-xxxx-xxxx-xxxx`.
    """

    model_config = ConfigDict(frozen=True, extra="ignore")

    id: str = Field(default="")


class OsvResponse(BaseModel):
    """What an OSV query endpoint answers with.

    A third party's document, so the parse is total: anything that is
    not the shape claimed reads as an unreachable source rather than
    raising. That is what the bare `except (ValueError, AttributeError)`
    around `.get("vulns")` was for — `AttributeError` because a response
    that parsed to a list rather than an object has no `.get`.

    One behaviour is deliberately different. `{"vulns": "nope"}` used to
    read as a reachable source with no advisories, because `"nope" or []`
    is truthy and iterating a string yields characters that are not
    dicts. That was an accident of the expression, not a decision, and
    it is the one MIRI-CLI-028 warns about: a malformed answer became
    "nothing covers this version". It now reads as unreachable, which is
    what it is. `{"vulns": null}` still reads as an answer of none —
    see the validator below.

    Attributes:
        vulns: The advisory records covering the queried version.
    """

    model_config = ConfigDict(frozen=True, extra="ignore")

    vulns: list[OsvRecord] = Field(default_factory=list)

    @field_validator("vulns", mode="before")
    @classmethod
    def _null_is_no_advisories(cls, value: JsonValue) -> JsonValue:
        """Read an explicit null as an empty list.

        `{"vulns": null}` is an endpoint answering "none", which the
        `.get("vulns") or []` this replaces read correctly. Rejecting it
        would report a source that answered as unreachable, and turn "no
        advisories cover this version" into "could not check" — the one
        distinction MIRI-CLI-028 is about.

        Args:
            value: The raw `vulns` value.

        Returns:
            The value, with null mapped to an empty list.
        """
        return [] if value is None else value

    @classmethod
    def of(cls, body: str) -> OsvResponse | None:
        """Parse one endpoint's response body.

        Args:
            body: The raw response body.

        Returns:
            The response, or None when it is not a readable OSV answer.
        """
        try:
            return cls.model_validate_json(body)
        except (ValueError, ValidationError):
            return None

    def identifiers(self) -> list[str]:
        """The advisory identifiers this response names.

        Returns:
            One identifier per record that carries a non-empty one.
        """
        return [record.id for record in self.vulns if record.id]


class OsvEvent(BaseModel):
    """One event of an OSV affected range: where vulnerability starts or ends.

    Attributes:
        introduced: The first affected version; "0" for every version.
        fixed: The first version no longer affected.
        last_affected: The last version still affected.
    """

    model_config = ConfigDict(frozen=True, extra="ignore")

    introduced: str = Field(default="")
    fixed: str = Field(default="")
    last_affected: str = Field(default="")

    def position(self) -> Version:
        """Where the event sits on the version line, for sorting.

        Returns:
            Its version; "0" (every version) sorts first.

        Raises:
            InvalidVersion: When the event names no readable version.
        """
        spelled = self.introduced or self.fixed or self.last_affected or OSV_EARLIEST
        return Version(spelled)

    def leaves_affected(self, version: Version, affected: bool) -> bool:
        """Whether a version is affected once this event is taken into account.

        Args:
            version: The version to test.
            affected: Whether the events before this one left it affected.

        Returns:
            True when this event introduces the problem at or below the
            version; False when it fixes it at or below the version, or
            the last affected version is below it; otherwise `affected`.

        Raises:
            InvalidVersion: When the event names an unreadable version.
        """
        if self.introduced and Version(self.introduced) <= version:
            affected = True
        if self.fixed and Version(self.fixed) <= version:
            affected = False
        if self.last_affected and Version(self.last_affected) < version:
            affected = False
        return affected


class OsvRange(BaseModel):
    """An OSV affected range.

    Attributes:
        type: SEMVER, ECOSYSTEM or GIT.
        events: The range's events, in any order.
    """

    model_config = ConfigDict(frozen=True, extra="ignore")

    type: str = Field(default="")
    events: list[OsvEvent] = Field(default_factory=list)

    def contains(self, version: Version) -> bool:
        """Whether this range covers a version, as the OSV schema evaluates it.

        Args:
            version: The version to test.

        Returns:
            True when an `introduced` at or below the version is not
            closed by a `fixed` at or below it, or by a `last_affected`
            below it. A GIT range never covers a version.
        """
        if self.type not in OSV_VERSION_RANGE_TYPES:
            return False
        affected = False
        for event in sorted(self.events, key=OsvEvent.position):
            affected = event.leaves_affected(version, affected)
        return affected


class OsvAffected(BaseModel):
    """What one OSV record says it affects.

    Attributes:
        versions: Versions listed one by one.
        ranges: Ranges of versions.
    """

    model_config = ConfigDict(frozen=True, extra="ignore")

    versions: list[str] = Field(default_factory=list)
    ranges: list[OsvRange] = Field(default_factory=list)

    def covers(self, version: Version) -> bool:
        """Whether this entry covers a version.

        Args:
            version: The version to test.

        Returns:
            True when the version is listed or inside a range.
        """
        listed = any(_same_version(entry, version) for entry in self.versions)
        return listed or any(range_.contains(version) for range_ in self.ranges)


class OsvAdvisory(OsvRecord):
    """An OSV record as an offline archive holds it: the id and what it affects.

    Attributes:
        affected: The packages and versions it covers.
        withdrawn: When it was withdrawn; empty while it stands.
    """

    affected: list[OsvAffected] = Field(default_factory=list)
    withdrawn: str = Field(default="")

    def covers(self, version: Version) -> bool:
        """Whether this advisory stands and covers a version.

        Args:
            version: The version to test.

        Returns:
            False for a withdrawn record; otherwise whether any affected
            entry covers the version.
        """
        if self.withdrawn:
            return False
        return any(entry.covers(version) for entry in self.affected)


def covering_records(archive: bytes, version: str) -> list[str] | None:
    """The ids of the records in an OSV offline archive that cover a version.

    The archive is a zip of OSV JSON records, the shape OSV publishes its
    own offline databases in. It is a third party's document, so the read
    is total: a zip that will not open, a member that is not a record, or
    an archive past the size bounds reads as None, which the caller
    reports as an unreachable source and never as "no advisories".

    Args:
        archive: The zip's bytes.
        version: The running version.

    Returns:
        The covering ids, sorted; None when the archive cannot be read.
    """
    try:
        running = Version(version)
        with zipfile.ZipFile(io.BytesIO(archive)) as bundle:
            members = [
                info
                for info in bundle.infolist()
                if info.filename.endswith(OSV_RECORD_SUFFIX)
            ]
            unpacked = sum(info.file_size for info in members)
            if (
                len(members) > MAX_ARCHIVE_MEMBERS
                or unpacked > MAX_ARCHIVE_UNPACKED_BYTES
            ):
                return None
            records = [
                OsvAdvisory.model_validate_json(bundle.read(info)) for info in members
            ]
    except (zipfile.BadZipFile, ValueError, ValidationError, InvalidVersion):
        return None
    return sorted({record.id for record in records if record.covers(running)})


def _same_version(spelled: str, version: Version) -> bool:
    """Whether a listed version is this one.

    Args:
        spelled: The version as the record lists it.
        version: The running version.

    Returns:
        True when they name the same version; False when the listed one
        is not a version at all.
    """
    try:
        return Version(spelled) == version
    except InvalidVersion:
        return False


class GitHubAsset(BaseModel):
    """One file attached to a GitHub release.

    Attributes:
        name: The file's name.
        url: The REST API URL that serves its bytes to a request whose
            Accept is `application/octet-stream`.
    """

    model_config = ConfigDict(frozen=True, extra="ignore")

    name: str = Field(default="")
    url: str = Field(default="")

    def served_by_the_api(self) -> bool:
        """Whether GitHub's API serves the file, the one host the token goes to.

        Returns:
            True when the URL is on the API host.
        """
        return self.url.startswith(GITHUB_API_ROOT)


class GitHubRelease(BaseModel):
    """GitHub's latest-release document, as `check-update` reads it.

    The REST API's `releases/latest` answers the newest release that is
    neither a draft nor a prerelease, so the tag alone is the answer.

    Attributes:
        tag_name: The release's tag, such as `v0.12.0`.
        assets: The files attached to it.
    """

    model_config = ConfigDict(frozen=True, extra="ignore")

    tag_name: str = Field(default="")
    assets: list[GitHubAsset] = Field(default_factory=list)

    @classmethod
    def parse(cls, body: str) -> GitHubRelease | None:
        """Read a latest-release body.

        Args:
            body: The raw response body.

        Returns:
            The release, or None when the document is not one, which the
            caller reports as the tri-state "unknown" rather than as an
            error (MIRI-CLI-027).
        """
        try:
            return cls.model_validate_json(body)
        except (ValueError, ValidationError):
            return None

    def version(self) -> str:
        """The version this release is tagged with.

        Returns:
            The tag without its leading `v`; empty when there is no tag.
        """
        return self.tag_name.removeprefix(TAG_PREFIX)

    def asset_named(self, name: str) -> GitHubAsset | None:
        """The attached file with this name.

        Args:
            name: The file's name.

        Returns:
            The asset, or None when the release has no file by that name.
        """
        return next((asset for asset in self.assets if asset.name == name), None)


class UpdateUrgency(StrEnum):
    """The standard's closed set of update urgencies (CLI Spec §5.1)."""

    NONE = "none"
    ROUTINE = "routine"
    RECOMMENDED = "recommended"
    SECURITY = "security"

    @classmethod
    def of(cls, advisories: Sequence[str], update_available: bool) -> UpdateUrgency:
        """The urgency a known comparison earns (MIRI-CLI-028).

        Urgency joins the running version against the authoritative
        advisory sources. Fleet policy gates on this field, so reporting
        `routine` while a record covers the running version demotes a
        security release to one nobody prioritises.

        Args:
            advisories: Advisory records covering the running version.
            update_available: Whether the manifest names a newer release.

        Returns:
            SECURITY when an advisory covers the running version, ROUTINE
            when a newer release exists, NONE otherwise.
        """
        if advisories:
            return cls.SECURITY
        if update_available:
            return cls.ROUTINE
        return cls.NONE


class UpdateState(StrEnum):
    """What a person is told about their version, one case each."""

    #: The manifest did not answer: the tri-state's null.
    UNKNOWN = "unknown"
    #: An advisory covers the running version.
    SECURITY = "security"
    #: A newer release exists.
    AVAILABLE = "available"
    #: This is the latest release.
    CURRENT = "current"


class UpdatePayload(BaseModel):
    """Machine payload for `miri check-update` (CLI Spec §5.1 shape).

    Attributes:
        latest: The newest release's version; None when the manifest was
            not read.
        update_available: Tri-state per MIRI-CLI-027 — True/False when the
            manifest answered, None (wire ``null``) when it is unreachable:
            "not knowable right now" is a successful answer, not an error.
        advisories: Identifiers of advisory records covering the RUNNING
            version (MIRI-CLI-028). Empty when none cover it, and equally
            empty when no source could be reached — the two are
            distinguished by the stderr warning, never by inventing a
            verdict from silence.
    """

    model_config = ConfigDict(frozen=True)

    command: str = Field(default="check-update")
    current: str = Field(default="")
    # None (wire null) when the manifest was not read, as the standard's
    # §5.1 shows it; this said "" for an unknown latest release.
    latest: str | None = Field(default=None)
    update_available: bool | None = Field(default=None)
    urgency: UpdateUrgency = Field(default=UpdateUrgency.NONE)
    advisories: list[str] = Field(default_factory=list)
    manifest: str = Field(default="")
    install_hint: str = Field(default="")

    def state(self) -> UpdateState:
        """Which of the four answers this payload gives.

        The command re-derived this from `update_available` and
        `advisories` after the service had already used the same two
        fields to set `urgency`.

        Returns:
            UNKNOWN when the manifest did not answer; otherwise SECURITY,
            AVAILABLE or CURRENT, in that order of precedence.
        """
        if self.update_available is None:
            return UpdateState.UNKNOWN
        if self.advisories:
            return UpdateState.SECURITY
        if self.update_available:
            return UpdateState.AVAILABLE
        return UpdateState.CURRENT


#: The standard's names for a schema bump's two versions (CLI spec §5.2).
WIRE_FROM: Final[str] = "from"
WIRE_TO: Final[str] = "to"


class SchemaVersionChange(BaseModel):
    """A release's bump of a document's `schema_version` (CLI spec §5.2).

    The standard spells the pair `from` and `to`, which the fields take
    as aliases: a published change reads back as the same model, which
    the MCP server checks every changelog answer against. Code names
    them `before` and `after`.

    Attributes:
        before: The version the previous release wrote (`from`).
        after: The version this release writes (`to`).
    """

    model_config = ConfigDict(frozen=True, validate_by_name=True)

    before: str = Field(alias=WIRE_FROM)
    after: str = Field(alias=WIRE_TO)

    def to_wire(self) -> dict[str, str]:
        """The change as the standard spells it.

        Returns:
            `{"from": before, "to": after}`.
        """
        return {WIRE_FROM: self.before, WIRE_TO: self.after}


class ExitCodeChange(BaseModel):
    """A release's change to what an exit code means (CLI spec §5.2).

    Attributes:
        code: The exit status.
        was: What it meant before.
        now: What it means from this release.
    """

    model_config = ConfigDict(frozen=True)

    code: int
    was: str
    now: str


class Release(BaseModel):
    """One release's machine-readable changes.

    Attributes:
        version: The release.
        added: Surfaces it added, each named first in its entry.
        changed: Behaviour it changed, in words.
        deprecated: Surfaces it deprecated.
        removed: Surfaces it removed.
        schema_version_change: Its `schema_version` bump, or None.
        exit_code_changes: The exit codes whose meaning it changed.
    """

    model_config = ConfigDict(frozen=True)

    version: str = Field(default="")
    added: list[str] = Field(default_factory=list)
    changed: list[str] = Field(default_factory=list)
    deprecated: list[DeprecatedSurface] = Field(default_factory=list)
    removed: list[str] = Field(default_factory=list)
    schema_version_change: SchemaVersionChange | None = None
    exit_code_changes: list[ExitCodeChange] = Field(default_factory=list)

    def deprecations(self) -> tuple[DeprecatedSurface, ...]:
        """What this release deprecated, as an immutable copy.

        Returns:
            The records. Each describes itself with `describe()`, so a
            renderer never re-derives the wording.
        """
        return tuple(self.deprecated)

    @field_serializer("deprecated")
    def _serialize_deprecated(
        self, entries: list[DeprecatedSurface]
    ) -> list[dict[str, str]]:
        """Publish the contract fields of each deprecation, and no more.

        The record also carries `kind` and `carrier`, which steer where
        `--describe` renders the lifecycle block. Those are ours: putting
        them on the wire would invite a consumer to branch on an internal
        that carries no promise.

        Args:
            entries: The deprecation records for this release.

        Returns:
            One wire object per record.
        """
        return [entry.to_wire() for entry in entries]

    @field_serializer("schema_version_change")
    def _serialize_schema_change(
        self, change: SchemaVersionChange | None
    ) -> dict[str, str] | None:
        """Publish a schema bump under the standard's `from` and `to`.

        Args:
            change: The bump, or None.

        Returns:
            The wire object, or None.
        """
        return change.to_wire() if change is not None else None


class ChangelogPayload(BaseModel):
    """Machine payload for `miri changelog`."""

    model_config = ConfigDict(frozen=True)

    command: str = Field(default="changelog")
    releases: list[Release] = Field(default_factory=list)


class VersionPayload(BaseModel):
    """Machine payload for `miri version` / `miri --version`."""

    model_config = ConfigDict(frozen=True)

    command: str = Field(default="version")
    name: str = Field(default="miri")
    version: str = Field(default="unknown")
