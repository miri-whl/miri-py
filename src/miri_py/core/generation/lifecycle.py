"""What the lifecycle document says about supporting a package.

The support block was assembled inline as `dict[str, Any]` with a
conditional key: `{"status": "active"}`, then `security_policy` added
only when the project declared one. Whether a key appears is a rule, so
the rule belongs on a type rather than at the one call site that happens
to apply it today.
"""

from __future__ import annotations

from enum import StrEnum
from typing import Final

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    JsonValue,
    ValidationError,
    field_validator,
)


class SupportStatus(StrEnum):
    """How actively a package is supported.

    The vocabulary is `lifecycle-v1.json`'s, and the builder validates
    every document against that schema before returning it — so a member
    the schema does not list is a member no document can carry. This
    declared `UNSUPPORTED = "unsupported"` where the schema says `eol`,
    which made the terminal status unbuildable: `to_wire()` produced
    `{"status": "unsupported"}` and `LifecycleBuilder.build` raised
    `LifecycleBuildError` on it. Nothing set a status yet, so the whole
    generator ran on the default and never reached it.
    """

    ACTIVE = "active"
    MAINTENANCE = "maintenance"
    DEPRECATED = "deprecated"
    EOL = "eol"

    def needs_replacement(self) -> bool:
        """Whether a document at this status must name a successor.

        Returns:
            True for the two statuses that end a package's life —
            MIRI-PY-033 fails a document that reaches one without
            `support.replacement`.
        """
        return self in (SupportStatus.DEPRECATED, SupportStatus.EOL)


# No security policy was declared.
SECURITY_POLICY_UNDECLARED: Final[str] = ""


class ClaimedIdentity(BaseModel):
    """The `identity` block a served document claims for itself.

    Two readers walked to the same value with their own guards — the
    generator, deciding whether a rebuild conflicts with the version
    already on disk, and the MCP provider, deciding whether a document
    claims to be a package it is not. Both wrote
    `document.get("identity")`, an `isinstance` check, then
    `identity.get("purl")`, and disagreed about what a malformed block
    meant.

    The document is a publisher's, so the parse is total: any shape
    other than the one claimed reads as no claim.

    Attributes:
        purl: The package URL the document claims.
    """

    model_config = ConfigDict(frozen=True, extra="allow")

    purl: str = Field(default="")


class DocumentIdentity(BaseModel):
    """The identity-carrying slice of any agent-metadata document.

    Attributes:
        identity: The claimed identity, empty when the document makes no
            claim.
    """

    model_config = ConfigDict(frozen=True, extra="ignore")

    identity: ClaimedIdentity = Field(default_factory=ClaimedIdentity)

    @classmethod
    def claimed_purl(cls, document: JsonValue) -> str:
        """The purl one document claims, if it claims one.

        Args:
            document: The parsed document, of whatever shape it turned
                out to be.

        Returns:
            The claimed purl, or "" when the document is not an object,
            declares no identity, or declares one of the wrong shape.
        """
        try:
            return cls.model_validate(document).identity.purl
        except ValidationError:
            return ""


class UpdateCheckType(StrEnum):
    """How a consumer learns that a new release exists.

    `lifecycle-v1.json` fixes this enum. It was spelled three times: a
    `Final[str]` in the builder, a two-element frozenset in the checks'
    constants, and a free `type: str` on two reader models — so the
    writer and the readers agreed only by inspection.
    """

    PYPI_JSON = "pypi-json"
    PEP700_INDEX = "pep700-index"


class AdvisorySourceKind(StrEnum):
    """Where a package's advisories are published.

    The same three values `linter/checks/constants.AdvisorySourceType`
    names, declared here because the builder writes them and the
    schema owns them. The two must not drift; a test pins them equal.
    """

    OSV = "osv"
    OSV_INTERNAL = "osv-internal"
    OSV_LOCAL = "osv-local"


class AdvisorySource(BaseModel):
    """One entry of `advisory_sources`.

    Three spellings of this block existed: a reader model in the
    checks with `type`/`url`/`path`, another in `cli/describe` with
    `type`/`ecosystem`/`url`/`authoritative`, and the builder writing a
    fourth shape as a dict literal. The schema names exactly four
    fields with `additionalProperties: false`, which is the second of
    those.

    `path` was not one of them, and never could be: the schema forbids
    it and requires `url`. It came from reading the standard's phrase
    "a well-formed URL or path" (MIRI-PY-018) as two fields, when it
    describes what the single `url` field may contain — for `osv-local`,
    a local path.

    Attributes:
        type: Which kind of source this is.
        ecosystem: The ecosystem the source indexes, when it says.
        url: Where it lives. For `osv-local` this is a local path.
        authoritative: Whether the publisher vouches for it.
    """

    model_config = ConfigDict(frozen=True, extra="allow")

    type: str = Field(default="")
    ecosystem: str = Field(default="")
    url: str = Field(default="")
    authoritative: bool | None = Field(default=None)

    def location(self) -> str:
        """Where this source is.

        Returns:
            The `url`, which for `osv-local` carries a path.
        """
        return self.url

    def kind(self) -> AdvisorySourceKind | None:
        """The declared kind, when this entry names one.

        Returns:
            The member, or None for a type no schema-valid document
            may carry.
        """
        return next((k for k in AdvisorySourceKind if k.value == self.type), None)


class UpdateCheckBlock(BaseModel):
    """The `update_check` section of the lifecycle document.

    Attributes:
        type: How updates are checked for.
        url: The endpoint to read.
    """

    model_config = ConfigDict(frozen=True, extra="allow")

    type: str = Field(default="")
    url: str = Field(default="")


class SupportBlock(BaseModel):
    """The `support` section of the lifecycle document.

    Attributes:
        status: How actively the package is supported.
        supported_versions: Which release lines still get fixes.
        eol_date: When support ends, for a package that has said.
        replacement: What supersedes it, for the statuses that need one.
        security_policy: Where to report a vulnerability, or
            SECURITY_POLICY_UNDECLARED when the project names nowhere.
    """

    model_config = ConfigDict(frozen=True)

    status: SupportStatus = Field(default=SupportStatus.ACTIVE)
    # `| None`, like its two siblings below, because `to_wire` and
    # `LifecycleDraft.as_document` both publish with `exclude_none`.
    # An empty list is not None, so a default of `[]` would put
    # `supported_versions: []` into every document — a key the schema
    # allows but that says a package supports no versions.
    supported_versions: list[str] | None = Field(default=None)
    eol_date: str | None = Field(default=None)
    replacement: str | None = Field(default=None)
    security_policy: str | None = Field(default=None)

    @field_validator("security_policy", mode="before")
    @classmethod
    def _an_empty_policy_is_no_policy(cls, value: JsonValue) -> JsonValue:
        """A project that names nowhere declares nothing.

        `declares_security_policy()` tests truthiness, so `""` has
        always counted as undeclared — and the generator passes exactly
        that for a project with no policy URL. `exclude_none` alone
        would publish `"security_policy": ""`, which points an agent at
        an empty string instead of omitting the key, and MIRI-PY-027 is
        specifically about not doing that.

        Args:
            value: The raw policy value.

        Returns:
            The value, with an empty string read as absent.
        """
        return None if value == SECURITY_POLICY_UNDECLARED else value

    def declares_security_policy(self) -> bool:
        """Whether the project names somewhere to report a vulnerability.

        Returns:
            True when a usable policy URL is present.
        """
        return bool(self.security_policy)

    def to_wire(self) -> dict[str, str]:
        """This block as the lifecycle document carries it.

        A declared security policy is where an agent — or a human — is
        told to report a vulnerability. Omitting the key entirely is
        better than pointing at a dead URL, so it appears only when the
        project actually names one (MIRI-PY-027).

        Returns:
            The keys the document should contain.
        """
        wire: dict[str, str] = self.model_dump(mode="json", exclude_none=True)
        return wire
