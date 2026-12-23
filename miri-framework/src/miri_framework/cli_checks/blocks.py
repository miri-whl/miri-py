"""The blocks of a CLI's `--describe` that the identity rules read.

Typed loosely on purpose: the document is the subject's, and a value of the
wrong type is a finding for a rule to report, not an error to raise. Each
rule reads the document through `read_declared`, which fails the rule when
there is no usable document, as every rule that reads `--describe` does.
"""

from __future__ import annotations

import re
from enum import StrEnum
from typing import Final

from pydantic import BaseModel, ConfigDict, Field, JsonValue, ValidationError

from ..cli.describe import Distribution as Distribution
from ..engine.findings import CheckOutcome, Violation
from ..engine.models import CheckDefinition
from ..operators.cli_subject import CliSubject, DescribeReading
from .describe import LOCATION_DESCRIBE

#: A purl's type, which says where the artifact is distributed.
PURL_TYPE: Final[re.Pattern[str]] = re.compile(r"^pkg:([a-z][a-z0-9.+-]*)/")
#: The purl type of direct binary distribution, and the qualifier that
#: brings it into the composition check's scope.
GENERIC: Final[str] = "generic"
REPOSITORY_URL_QUALIFIER: Final[str] = "repository_url="
#: The only ways the blocks can fail to read: every other field takes any
#: JSON value and leaves judging it to the rule.
NOT_AN_ENTRY: Final[str] = "advisory_sources[{index}] is not an object"
MALFORMED: Final[str] = (
    "--describe's identity or support is not an object, or "
    "identity.build_info is not one"
)


class SourceType(StrEnum):
    """The advisory source types describe-v2 allows."""

    OSV = "osv"
    OSV_INTERNAL = "osv-internal"
    OSV_LOCAL = "osv-local"


class Coverage(StrEnum):
    """What `advisory_coverage` can say."""

    AUTHORITATIVE = "authoritative"
    NONE = "none"


SOURCE_TYPES: Final[tuple[str, ...]] = tuple(member.value for member in SourceType)

OWN_SOURCE_TYPES: Final[tuple[str, ...]] = (
    SourceType.OSV_INTERNAL.value,
    SourceType.OSV_LOCAL.value,
)


class AdvisoryEntry(BaseModel):
    """One `advisory_sources` entry, as the rules read it.

    Typed loosely on purpose: the document is the subject's, and a wrong
    type is a finding to report, not an error to raise.

    Attributes:
        type: The source type.
        url: The endpoint or archive.
        ecosystem: The OSV ecosystem, for public OSV.
        authoritative: Whether it covers the tool itself; true when absent.
    """

    model_config = ConfigDict(frozen=True, extra="ignore")

    type: JsonValue = None
    url: JsonValue = None
    ecosystem: JsonValue = None
    authoritative: JsonValue = True

    def covers_the_tool(self) -> bool:
        """Whether the entry is authoritative for the tool itself.

        Returns:
            False only when it says `authoritative: false`.
        """
        return self.authoritative is not False

    def is_public_osv(self) -> bool:
        """Whether the entry is public OSV.

        Returns:
            True for type `osv`.
        """
        return self.type == SourceType.OSV


class BuildInfo(BaseModel):
    """`identity.build_info`, as far as embedded modules.

    Attributes:
        embedded_modules: Whether the binary carries its module inventory.
    """

    model_config = ConfigDict(frozen=True, extra="ignore")

    embedded_modules: JsonValue = None


class Identity(BaseModel):
    """`identity`, as the rules read it.

    Attributes:
        purl: The join key.
        version: The release version.
        distribution: open-source or private.
        sbom: Where the release's SBOM is.
        build_info: How the binary was built.
    """

    model_config = ConfigDict(frozen=True, extra="ignore")

    purl: JsonValue = None
    version: JsonValue = None
    distribution: JsonValue = None
    sbom: JsonValue = None
    build_info: BuildInfo | None = None

    def purl_type(self) -> str | None:
        """The purl's type.

        Returns:
            The type, or None when `purl` is not a purl.
        """
        found = PURL_TYPE.match(self.purl) if isinstance(self.purl, str) else None
        return found[1] if found else None

    def distributed_directly(self) -> bool:
        """Whether the purl says the binary is distributed directly.

        Returns:
            True for a `pkg:generic` purl with a `repository_url` qualifier.
        """
        return (
            self.purl_type() == GENERIC
            and isinstance(self.purl, str)
            and REPOSITORY_URL_QUALIFIER in self.purl.partition("?")[2]
        )


class Support(BaseModel):
    """`support`, as far as the rules here read it.

    Attributes:
        status: The lifecycle status.
        replacement: The successor.
        security_policy: Where to report a vulnerability.
    """

    model_config = ConfigDict(frozen=True, extra="ignore")

    status: JsonValue = None
    replacement: JsonValue = None
    security_policy: JsonValue = None


class Declared(BaseModel):
    """The top-level blocks of a `--describe` document the rules read.

    Attributes:
        identity: Who the tool is.
        support: Its lifecycle statement.
        advisory_sources: Where advisories against it are.
        advisory_coverage: Whether any source covers the tool itself.
    """

    model_config = ConfigDict(frozen=True, extra="ignore")

    identity: Identity = Field(default_factory=Identity)
    support: Support | None = None
    advisory_sources: JsonValue = None
    advisory_coverage: JsonValue = Coverage.AUTHORITATIVE.value

    def entries(self) -> tuple[list[tuple[int, AdvisoryEntry]], list[str]]:
        """The advisory sources, by position, and the entries that aren't objects.

        Returns:
            Each readable entry with its index, and one problem per entry
            that isn't an object.
        """
        raw = self.advisory_sources
        if not isinstance(raw, list):
            return [], []
        entries = [
            (index, AdvisoryEntry.model_validate(item))
            for index, item in enumerate(raw)
            if isinstance(item, dict)
        ]
        problems = [
            NOT_AN_ENTRY.format(index=index)
            for index, item in enumerate(raw)
            if not isinstance(item, dict)
        ]
        return entries, problems


def read_declared(
    subject: CliSubject, definition: CheckDefinition
) -> tuple[DescribeReading, Declared] | CheckOutcome:
    """Read the subject's `--describe`, or the failure that ends the rule.

    Args:
        subject: The CLI under judgement.
        definition: The check.

    Returns:
        The reading and its blocks; or a failed outcome when there is no
        usable document.
    """
    reading = subject.describe()
    problem = reading.problem
    if reading.document is not None:
        try:
            return reading, Declared.model_validate(reading.document)
        except ValidationError:
            problem = MALFORMED
    return fail(definition, [problem], LOCATION_DESCRIBE)


def fail(
    definition: CheckDefinition, problems: list[str], location: str
) -> CheckOutcome:
    """A failed outcome with one violation per problem.

    Args:
        definition: The check.
        problems: What fired.
        location: Where in the document.

    Returns:
        The outcome.
    """
    return CheckOutcome.failed(
        definition,
        [
            Violation.for_check(definition, problem, location=location)
            for problem in problems
        ],
    )


def judged(
    definition: CheckDefinition, problems: list[str], location: str
) -> CheckOutcome:
    """Pass when nothing fired, and fail otherwise.

    Args:
        definition: The check.
        problems: What fired.
        location: Where in the document.

    Returns:
        The outcome.
    """
    if problems:
        return fail(definition, problems, location)
    return CheckOutcome.passed(definition)
