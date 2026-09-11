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
from pydantic import BaseModel, ConfigDict, Field, JsonValue, ValidationError

from ..constants import FILE_LIFECYCLE
from ..context import METADATA_SCHEMAS, WheelContext
from ..findings import CheckOutcome, Violation
from ..models import CheckDefinition

CheckImpl = Callable[[WheelContext, CheckDefinition], CheckOutcome]

_SCHEMAS_PACKAGE: Final[str] = "miri_py.schemas"


def _load_metadata_schema(schema_filename: str) -> dict[str, JsonValue]:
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
    """One entry of `advisory_sources`.

    Attributes:
        type: Which kind of source this is.
        url: Where it lives, for a hosted source.
        path: Where it lives, for a bundled one.
    """

    model_config = ConfigDict(frozen=True, extra="allow")

    type: str = ""
    url: str = ""
    path: str = ""

    def location(self) -> str:
        """Wherever this source is, by whichever field carries it.

        Returns:
            The url, else the path, else an empty string — which is what
            `source.get("url") or source.get("path") or ""` said.
        """
        return self.url or self.path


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
