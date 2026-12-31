"""Builder for agent-metadata/lifecycle.json (lifecycle-v1).

Generates the identity / advisory-source / update-check / support declaration
required by the MIRI Standard's Lifecycle and Security Metadata specification.
Open-source defaults follow spec §4.1 (public OSV with ecosystem PyPI, the
PyPI JSON API for update checks, a ``pkg:pypi/`` purl with the PEP 503
normalized name); private-distribution values are caller-supplied per §5.

The document is validated against the vendored lifecycle-v1.json schema
before it is returned — an invalid lifecycle.json is a build failure, never
an artifact.
"""

from __future__ import annotations

import json
from collections.abc import Mapping, Sequence
from importlib import resources
from typing import Final

import jsonschema
from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    JsonValue,
    ValidationError,
)

from miri_framework.purl import Purl

from .....core.json_types import JsonObject
from .....core.lifecycle import (
    AdvisorySource,
    AdvisorySourceKind,
    ArtifactKind,
    SupportBlock,
    SupportStatus,
    UpdateCheckBlock,
    UpdateCheckType,
)
from .....core.models import PackageInfo
from .....core.naming import normalize_name
from .....core.pyproject import LifecycleTable
from .....core.timestamps import utc_stamp

MIRI_LIFECYCLE_VERSION: Final[str] = "0.1"
SCHEMA_LIFECYCLE: Final[str] = "lifecycle-v1.json"
SCHEMAS_PACKAGE: Final[str] = "miri_py.schemas"

DISTRIBUTION_OPEN_SOURCE: Final[str] = "open-source"
DISTRIBUTION_PRIVATE: Final[str] = "private"

# Open-source defaults (Lifecycle spec §4.1).
DEFAULT_REGISTRY_URL: Final[str] = "https://pypi.org/simple/"
OSV_QUERY_URL: Final[str] = "https://api.osv.dev/v1/query"
OSV_ECOSYSTEM_PYPI: Final[str] = "PyPI"
ADVISORY_TYPE_OSV: Final[str] = "osv"
UPDATE_CHECK_TYPE_PYPI_JSON: Final[str] = "pypi-json"
PYPI_JSON_URL_TEMPLATE: Final[str] = "https://pypi.org/pypi/{name}/json"

#: Where a declared purl takes the release version, so a project names
#: its channel once rather than editing the purl at every release:
#: `pkg:generic/thing@{version}?repository_url=https://...`.
PURL_VERSION_SLOT: Final[str] = "{version}"

#: `pkg:pypi/<name>@<version>`, the default when nothing is declared.
PURL_PYPI_TEMPLATE: Final[str] = "pkg:pypi/{name}@{version}"

# The vocabulary lives on `SupportStatus`, which the schema pins.
SUPPORT_STATUS_ACTIVE: Final[str] = SupportStatus.ACTIVE.value

SCHEMA_URL_LIFECYCLE: Final[str] = (
    "https://miri-whl.github.io/schemas/lifecycle-v1.json"
)

# The order the document has always been written in. A model serialises
# in field order and `generated_at` is stamped last, so the order is
# restated here rather than left to depend on where a field is declared.
FIELD_GENERATED_AT: Final[str] = "generated_at"
FIELD_IDENTITY: Final[str] = "identity"

DOCUMENT_KEY_ORDER: Final[tuple[str, ...]] = (
    "$schema",
    "miri_lifecycle_version",
    FIELD_GENERATED_AT,
    FIELD_IDENTITY,
    "advisory_sources",
    "update_check",
    "support",
    "artifact_kind",
    "vex",
)


def _coherent_purl(declared: str | None, normalized: str, version: str) -> str:
    """The purl to write, defaulted or checked.

    A declared purl may name any type the schema's pattern admits, which
    is how a package distributed outside a Python index says what it is.
    What it may not do is disagree with the distribution it describes:
    MIRI-PY-019 clauses 1 and 2 compare the purl's name and version
    against METADATA whatever the type is, so a purl that fails them
    here would ship and fail the linter afterwards. Refusing at build
    time reports it where it can still be fixed.

    The name compared is the last path segment, because a purl type with
    a namespace (`pkg:github/acme/thing@1.0`) carries the distribution
    name only in its final component.

    Args:
        declared: The purl from `[tool.miri.lifecycle]`, when set.
        normalized: The PEP 503 normalized distribution name.
        version: The release version.

    Returns:
        The declared purl, or the PyPI default when none was declared.

    Raises:
        LifecycleBuildError: When a declared purl is malformed or names
            another distribution or version.
    """
    if not declared:
        return PURL_PYPI_TEMPLATE.format(name=normalized, version=version)
    # Any purl type the schema admits, not only `pkg:pypi`: a package
    # outside a Python index names its own. Parsed rather than matched,
    # because `pkg:generic/x@1.0?repository_url=...` carries qualifiers
    # after its version and a regular expression read them as part of it.
    declared = declared.strip().replace(PURL_VERSION_SLOT, version)
    parsed = Purl.parse(declared)
    if parsed is None:
        raise LifecycleBuildError(
            f"[tool.miri.lifecycle] purl {declared!r} is not a purl with a "
            "version: expected pkg:<type>/<name>@<version>"
        )
    name, declared_version = parsed.name, parsed.version
    if normalize_name(name) != normalized:
        raise LifecycleBuildError(
            f"[tool.miri.lifecycle] purl names {name!r}, but this "
            f"distribution is {normalized!r}"
        )
    if declared_version != version:
        raise LifecycleBuildError(
            f"[tool.miri.lifecycle] purl pins version {declared_version!r}, "
            f"but this release is {version!r}"
        )
    return declared


class IdentityBlock(BaseModel):
    """The `identity` block of the document being built.

    `source_repository` is optional in the schema, which the dict this
    replaces expressed by assigning the key only in the branch that had
    a value. The field is left unset for the same effect, so the key is
    absent rather than empty — `additionalProperties` is false here and
    an empty string is not the same claim as no claim.

    Attributes:
        purl: The package URL this release is published under.
        distribution: `open-source` or `private`.
        registry: The index the artifact is published to.
        source_repository: Where the source lives, when known.
    """

    model_config = ConfigDict(frozen=True)

    purl: str = Field(default="")
    distribution: str = Field(default="")
    registry: str = Field(default="")
    source_repository: str = Field(default="")

    @classmethod
    def of(
        cls, *, purl: str, distribution: str, registry: str, source_repository: str
    ) -> IdentityBlock:
        """The block, with the optional field set only when it has one.

        Args:
            purl: The package URL.
            distribution: `open-source` or `private`.
            registry: The index URL.
            source_repository: The repository URL, or "" when unknown.

        Returns:
            The block. An unset `source_repository` stays out of the
            document rather than appearing as an empty string.
        """
        if not source_repository:
            return cls(purl=purl, distribution=distribution, registry=registry)
        return cls(
            purl=purl,
            distribution=distribution,
            registry=registry,
            source_repository=source_repository,
        )


class LifecycleDraft(BaseModel):
    """The lifecycle document as this builder assembles it.

    Built as a `JsonObject` literal with two conditional keys
    assigned afterwards. The schema sets `additionalProperties: false`
    at every level, so which keys appear is the contract — `vex` and
    `source_repository` appear only when there is something to say, and
    `exclude_unset` is what keeps that true without a branch per key.

    `advisory_sources`, `update_check` and `support` were carried as
    bare documents, justified as caller-supplied with the vendored
    schema as their authority. That schema is vendored here, so the
    shape was known and declared nowhere — and neither `SupportBlock`
    modelled `supported_versions` or `eol_date`, which the schema
    defines, so a caller could only reach them by passing a raw dict.
    They are declared models now; the schema check still runs, and
    still has the last word on a document.

    Attributes:
        schema_url: The `$schema` pointer, written verbatim.
        miri_lifecycle_version: Which lifecycle format this is.
        identity: What the wheel claims to be.
        advisory_sources: Where advisories are published.
        update_check: How a consumer learns about new releases.
        support: The package's lifecycle status.
        artifact_kind: `library` or `tool`, written only when declared:
            absent means library (lifecycle-v1, 0.10.0).
        vex: Where the VEX document is published, when one is.
    """

    model_config = ConfigDict(frozen=True, populate_by_name=True)

    schema_url: str = Field(default=SCHEMA_URL_LIFECYCLE, alias="$schema")
    miri_lifecycle_version: str = Field(default=MIRI_LIFECYCLE_VERSION)
    identity: IdentityBlock = Field(default_factory=IdentityBlock)
    advisory_sources: list[AdvisorySource] = Field(default_factory=list)
    update_check: UpdateCheckBlock = Field(default_factory=UpdateCheckBlock)
    support: SupportBlock = Field(default_factory=SupportBlock)
    artifact_kind: ArtifactKind | None = Field(default=None)
    vex: str | None = Field(default=None)

    def as_document(self) -> JsonObject:
        """This draft as the document that gets validated and written.

        Returns:
            The document, stamped with the build time. `generated_at` is
            read at serialisation rather than declared as a field so
            that two drafts built from the same inputs stay comparable.
        """
        document: JsonObject = self.model_dump(
            by_alias=True, exclude_none=True, exclude={FIELD_IDENTITY}
        )
        document[FIELD_IDENTITY] = self.identity.model_dump(exclude_unset=True)
        document[FIELD_GENERATED_AT] = utc_stamp()
        return {key: document[key] for key in DOCUMENT_KEY_ORDER if key in document}


class LifecycleBuildError(Exception):
    """The built lifecycle document failed schema validation."""


class LifecycleBuilder:
    """Builds schema-valid lifecycle.json documents at generation time."""

    def __init__(self) -> None:
        """Create the builder; the schema is loaded lazily on first build."""
        self._schema: JsonObject | None = None

    def _load_schema(self) -> JsonObject:
        """Load the vendored lifecycle schema once per builder.

        Returns:
            The parsed lifecycle-v1.json schema.
        """
        if self._schema is None:
            schema_text = (
                resources.files(SCHEMAS_PACKAGE) / SCHEMA_LIFECYCLE
            ).read_text()
            self._schema = json.loads(schema_text)
        return self._schema

    def from_project(
        self, package: PackageInfo, declared: LifecycleTable
    ) -> JsonObject:
        """Build the document a project's own declarations describe.

        Args:
            package: What the project says about itself.
            declared: Its `[tool.miri.lifecycle]` table.

        Returns:
            A dict validating against lifecycle-v1.json.

        Raises:
            LifecycleBuildError: As `build` raises it.
        """
        # A declared security policy is where an agent — or a human —
        # is told to report a vulnerability. Omitting the key entirely is
        # better than pointing at a dead URL, so it is passed only when
        # the project actually names one (MIRI-PY-027).
        support = SupportBlock(security_policy=package.security_policy)
        return self.build(
            package_name=package.name,
            version=package.version,
            source_repository=package.repository,
            support=support.to_wire(),
            distribution=declared.distribution or DISTRIBUTION_OPEN_SOURCE,
            purl=declared.purl,
            registry=declared.registry,
            advisory_sources=declared.advisory_sources,
            update_check=declared.update_check,
            vex=declared.vex,
            artifact_kind=declared.artifact_kind,
        )

    def build(
        self,
        package_name: str,
        version: str,
        distribution: str = DISTRIBUTION_OPEN_SOURCE,
        purl: str | None = None,
        registry: str | None = None,
        source_repository: str | None = None,
        advisory_sources: Sequence[AdvisorySource | Mapping[str, JsonValue]]
        | None = None,
        update_check: UpdateCheckBlock | Mapping[str, JsonValue] | None = None,
        support: SupportBlock | Mapping[str, JsonValue] | None = None,
        vex: str | None = None,
        artifact_kind: str | None = None,
    ) -> JsonObject:
        """Build a lifecycle.json document with open-source defaults.

        Args:
            package_name: The project name (normalized for the purl).
            version: The release version the purl pins.
            distribution: "open-source" (defaults injected per spec §4.1) or
                "private" (registry and advisory_sources must be supplied).
            purl: The package URL to declare. Defaults to
                `pkg:pypi/<normalized>@<version>`. `{version}` in it takes
                the release version. A package distributed
                outside a Python index declares its own type here; the
                name and version components must still agree with the
                distribution, because MIRI-PY-019 clauses 1 and 2 hold
                whatever the type is.
            registry: Index URL the artifact is published to; defaults to
                PyPI for open-source distribution.
            source_repository: Source repository URL, when known.
            advisory_sources: Overriding advisory source entries; for
                open-source distribution the public OSV entry is injected
                when omitted.
            update_check: Overriding update-check declaration; defaults to
                the PyPI JSON API for open-source distribution.
            support: Overriding support block; defaults to active status.
            vex: URL of a VEX document, when one exists.
            artifact_kind: `library` or `tool`, when declared. A tool is
                excluded from the five checks that judge a library's
                import API (0.10.0).

        Returns:
            A dict validating against lifecycle-v1.json.

        Raises:
            LifecycleBuildError: When required private-distribution values
                are missing, a declared purl does not cohere with the
                distribution, or the result fails schema validation.
        """
        normalized = normalize_name(package_name)
        if distribution == DISTRIBUTION_OPEN_SOURCE:
            registry = registry or DEFAULT_REGISTRY_URL
            # The spec 4.1 defaults, built rather than written as dict
            # literals whose keys were the model's field names.
            advisory_sources = advisory_sources or [
                AdvisorySource(
                    type=AdvisorySourceKind.OSV,
                    ecosystem=OSV_ECOSYSTEM_PYPI,
                    url=OSV_QUERY_URL,
                    authoritative=True,
                )
            ]
            update_check = update_check or UpdateCheckBlock(
                type=UpdateCheckType.PYPI_JSON,
                url=PYPI_JSON_URL_TEMPLATE.format(name=normalized),
            )
        else:
            if not registry or not advisory_sources or not update_check:
                raise LifecycleBuildError(
                    "private distribution requires explicit registry, "
                    "advisory_sources, and update_check (Lifecycle spec §5)"
                )

        # `LifecycleBuildError` is this builder's declared failure, and
        # callers catch it. Declaring the blocks moved the unknown-status
        # rejection earlier — pydantic now refuses at construction where
        # the schema gate used to refuse at the end — so the earlier
        # failure is reported under the same name.
        try:
            draft = LifecycleDraft(
                identity=IdentityBlock.of(
                    purl=_coherent_purl(purl, normalized, version),
                    distribution=distribution,
                    registry=registry or "",
                    source_repository=source_repository or "",
                ),
                # A caller may hand over models or the raw documents the
                # public API has always accepted; pydantic validates
                # either into the declared block.
                advisory_sources=list(advisory_sources or []),
                update_check=update_check or UpdateCheckBlock(),
                support=support or SupportBlock(),
                artifact_kind=artifact_kind,
                vex=vex,
            )
        except ValidationError as error:
            raise LifecycleBuildError(
                f"lifecycle schema validation failed: {error}"
            ) from error
        document = draft.as_document()

        try:
            jsonschema.validate(document, self._load_schema())
        except jsonschema.ValidationError as exc:
            raise LifecycleBuildError(
                f"built lifecycle.json fails schema validation: {exc.message}"
            )
        return document
