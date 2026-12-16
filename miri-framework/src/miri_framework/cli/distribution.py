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

from collections.abc import Sequence
from enum import StrEnum

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    JsonValue,
    ValidationError,
    field_serializer,
    field_validator,
)

from .deprecations import DeprecatedSurface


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


class PyPIReleaseInfo(BaseModel):
    """The `info` block of a PyPI JSON release manifest.

    Attributes:
        version: The latest published version.
    """

    model_config = ConfigDict(frozen=True, extra="ignore")

    version: str = Field(default="")


class PyPIRelease(BaseModel):
    """A PyPI JSON API release manifest, as this command reads it.

    Attributes:
        info: The release block naming the latest version.
    """

    model_config = ConfigDict(frozen=True, extra="ignore")

    info: PyPIReleaseInfo = Field(default_factory=PyPIReleaseInfo)

    @classmethod
    def version_in(cls, body: str) -> str:
        """The latest version a manifest body names.

        Args:
            body: The raw response body.

        Returns:
            The version, or "" when the document is unreadable or names
            none — which the caller reports as the tri-state "unknown"
            rather than as an error (MIRI-CLI-027).
        """
        try:
            return cls.model_validate_json(body).info.version
        except (ValueError, ValidationError):
            return ""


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
    latest: str = Field(default="")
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


class Release(BaseModel):
    """One release's machine-readable changes."""

    model_config = ConfigDict(frozen=True)

    version: str = Field(default="")
    added: list[str] = Field(default_factory=list)
    changed: list[str] = Field(default_factory=list)
    deprecated: list[DeprecatedSurface] = Field(default_factory=list)
    removed: list[str] = Field(default_factory=list)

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
