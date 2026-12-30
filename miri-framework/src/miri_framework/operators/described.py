"""A subject's `--describe`, read once into models every cli rule shares.

The document is the subject's, so it is read as a `Foreign` model: each
field has its real type, a value of the wrong type reads as absent and is
kept for the rule that judges it, and a command or flag that isn't an
object with a name is left out of its list. The writer's models in
`cli.describe` aren't reused: their defaults fill an absent mark with
false, and the rules here judge exactly that absence (a command runs bare
only when its entry says false in so many words, and MIRI-CLIX-001 fails
a command that never said).
"""

from __future__ import annotations

import re
from collections.abc import Iterator
from enum import StrEnum
from typing import Final

from pydantic import Field, StrictBool, StrictStr, TypeAdapter, ValidationError

from ..cli.deprecations import LifecycleStatus
from ..cli.describe import Distribution
from ..constants import SupportStatus
from ..foreign import Foreign
from .cli_declarations import STANDARD_CODES

#: How a describe-v2 document says what it is: its `$schema` names the
#: schema file, or, without one, its `schema_version` is "2".
SCHEMA_KEY: Final[str] = "$schema"
DESCRIBE_V2_MARK: Final[str] = "describe-v2"
DESCRIBE_V2_VERSION: Final[str] = "2"
#: The flag a command offers for a run that changes nothing.
DRY_RUN: Final[str] = "--dry-run"
#: The marks a flag can carry, by their names in the document.
FLAG_MARKS: Final[tuple[str, ...]] = ("mutating", "destructive", "open_world")
FIELD_LIFECYCLE: Final[str] = "lifecycle"
FIELD_IDENTITY: Final[str] = "identity"
FIELD_SUPPORT: Final[str] = "support"
FIELD_BUILD_INFO: Final[str] = "build_info"
FIELD_ADVISORY_SOURCES: Final[str] = "advisory_sources"
#: A purl's type, which says where the artifact is distributed.
PURL_TYPE: Final[re.Pattern[str]] = re.compile(r"^pkg:([a-z][a-z0-9.+-]*)/")
#: A purl without its version, qualifiers or subpath: what an OSV query
#: names the package by.
PURL_BASE: Final[re.Pattern[str]] = re.compile(r"^(pkg:[^@?#]+)")
#: The purl type of direct binary distribution, and the qualifier that
#: brings it into the composition check's scope.
GENERIC: Final[str] = "generic"
REPOSITORY_URL_QUALIFIER: Final[str] = "repository_url="

#: A surface: a command path, or a command path and one of its flags.
Surface = tuple[str, ...]

#: How a mark reads when the rule only needs the subject's intent:
#: pydantic's lax boolean, which takes "yes", "no", 1 and 0 as well.
LAX_BOOL: Final[TypeAdapter[bool]] = TypeAdapter(bool)


class SourceType(StrEnum):
    """The advisory source types describe-v2 allows."""

    OSV = "osv"
    OSV_INTERNAL = "osv-internal"
    OSV_LOCAL = "osv-local"

    def is_own(self) -> bool:
        """Whether the source is the tool's own, not public OSV.

        Returns:
            True for osv-internal and osv-local.
        """
        return self is not SourceType.OSV

    def is_queried(self) -> bool:
        """Whether the judge asks the source over HTTP, not from an archive.

        Returns:
            True for osv and osv-internal.
        """
        return self is not SourceType.OSV_LOCAL


class Coverage(StrEnum):
    """What `advisory_coverage` can say."""

    AUTHORITATIVE = "authoritative"
    NONE = "none"


class Lifecycle(Foreign):
    """A `lifecycle` block on a command or a flag.

    Attributes:
        status: active, deprecated or removed; None when absent or not
            one of the three.
        deprecated_since: The release that began the deprecation.
        removed_in: The release that removes the surface.
        replacement: The surface to use instead.
    """

    status: LifecycleStatus | None = None
    deprecated_since: StrictStr | None = None
    removed_in: StrictStr | None = None
    replacement: StrictStr | None = None

    @property
    def deprecated(self) -> bool:
        """Whether the block says the surface is deprecated.

        Returns:
            True for status `deprecated`.
        """
        return self.status is LifecycleStatus.DEPRECATED

    def is_dead_end(self) -> bool:
        """Whether a replacement that leads to this surface leads nowhere.

        Returns:
            True when the surface is deprecated or removed itself.
        """
        return self.status is not None and self.status.is_dead_end()


class DescribedFlag(Foreign):
    """A flag's entry.

    Attributes:
        name: The flag, as a caller types it.
        mutating: Whether passing it changes state; None when unsaid.
        destructive: Whether it runs untrusted code or destroys data.
        open_world: Whether it reaches off the machine (describe-v2).
        lifecycle: Its lifecycle block, when it carries one.
    """

    name: StrictStr
    mutating: StrictBool | None = None
    destructive: StrictBool | None = None
    open_world: StrictBool | None = None
    lifecycle: Lifecycle | None = None

    def marked(self, mark: str) -> bool:
        """Whether a mark says true, read for the subject's intent.

        Choosing which command a rule exercises reads the mark the way a
        person would: "yes" means true. Running a command bare never does;
        `DescribedCommand.declared_safe` asks for false in so many words.

        Args:
            mark: The mark's name in the document, e.g. "mutating".

        Returns:
            True when the mark is true, or written as a value that reads as
            true; False when it is false, absent or unreadable.
        """
        try:
            return LAX_BOOL.validate_python(self.written(mark))
        except ValidationError:
            return False

    def leaves_alone(self) -> bool:
        """Whether passing the flag changes nothing its command didn't.

        Returns:
            True when no mark is true, and none was given a value that
            isn't a boolean (which might have meant true).
        """
        marks = (self.mutating, self.destructive, self.open_world)
        misread = any(self.misread(mark) for mark in FLAG_MARKS)
        return not misread and all(mark is not True for mark in marks)


class DescribedCode(Foreign):
    """An `error_codes` entry written as an object.

    Attributes:
        code: The code.
    """

    code: StrictStr

    def __str__(self) -> str:
        """The code, so an object entry reads as the bare string would.

        Returns:
            The code.
        """
        return self.code


class DescribedCommand(DescribedFlag):
    """A command's entry, with its flags and subcommands.

    Attributes:
        uses_model: Whether it calls a language model (describe-v2);
            None when unsaid, which MIRI-CLIX-001 tells apart from false.
        flags: Its flags that read.
        subcommands: Its subcommands that read.
        error_codes: The codes it declares (describe-v2), bare or as
            objects.
    """

    uses_model: StrictBool | None = None
    flags: tuple[DescribedFlag, ...] = ()
    subcommands: tuple[DescribedCommand, ...] = ()
    error_codes: tuple[StrictStr | DescribedCode, ...] = ()

    def declared_safe(self) -> bool:
        """Whether the entry declares the command safe to run with no arguments.

        The owner's run policy for J4: a command runs bare only when its
        entry says false, in so many words, to all four of mutating,
        destructive, open_world and uses_model. The schema reads an absent
        field as false, but an absent field is a question nobody answered,
        so it is not enough to start a program on. A describe-v1 entry has
        no open_world or uses_model, so nothing in it qualifies.

        Returns:
            True when all four are present and false.
        """
        marks = (self.mutating, self.destructive, self.open_world, self.uses_model)
        return all(mark is False for mark in marks)

    def offers_dry_run(self) -> bool:
        """Whether the command declares a `--dry-run` flag.

        Returns:
            True when it does.
        """
        return any(flag.name == DRY_RUN for flag in self.flags)

    def codes(self) -> list[str]:
        """The codes the command declares.

        Returns:
            Each code, bare or from its object, in the document's order.
        """
        return [str(code) for code in self.error_codes]

    def surfaces(self, parents: Surface = ()) -> set[Surface]:
        """The command's path, its flags and everything below it.

        Args:
            parents: The command path above this command.

        Returns:
            Each command as its path, and each flag as its command's path
            followed by the flag.
        """
        path = (*parents, self.name)
        found: set[Surface] = {path, *((*path, flag.name) for flag in self.flags)}
        for subcommand in self.subcommands:
            found |= subcommand.surfaces(path)
        return found


class BuildInfo(Foreign):
    """`identity.build_info`, as far as embedded modules.

    Attributes:
        embedded_modules: Whether the binary carries its module inventory.
    """

    embedded_modules: StrictBool | None = None


class Identity(Foreign):
    """`identity`: who the tool is.

    Attributes:
        purl: The join key.
        version: The release version.
        distribution: open-source or private.
        sbom: Where the release's SBOM is.
        build_info: How the binary was built.
    """

    purl: StrictStr | None = None
    version: StrictStr | None = None
    distribution: Distribution | None = None
    sbom: StrictStr | None = None
    build_info: BuildInfo | None = None

    def purl_type(self) -> str | None:
        """The purl's type.

        Returns:
            The type, or None when `purl` is not a purl.
        """
        found = PURL_TYPE.match(self.purl or "")
        return found[1] if found else None

    def purl_base(self) -> str:
        """The purl without its version, qualifiers or subpath.

        Returns:
            The base; empty when `purl` is not a purl.
        """
        found = PURL_BASE.match(self.purl or "")
        return found[1] if found else ""

    def distributed_directly(self) -> bool:
        """Whether the purl says the binary is distributed directly.

        Returns:
            True for a `pkg:generic` purl with a `repository_url` qualifier.
        """
        qualifiers = (self.purl or "").partition("?")[2]
        return self.purl_type() == GENERIC and REPOSITORY_URL_QUALIFIER in qualifiers

    def embeds_modules(self) -> bool:
        """Whether the binary says it carries its module inventory.

        Returns:
            True when `build_info.embedded_modules` is true.
        """
        return self.build_info is not None and self.build_info.embedded_modules is True


class Support(Foreign):
    """`support`: the tool's lifecycle statement.

    Attributes:
        status: The lifecycle status; None when absent or outside the
            vocabulary.
        replacement: The successor.
        security_policy: Where to report a vulnerability.
    """

    status: SupportStatus | None = None
    replacement: StrictStr | None = None
    security_policy: StrictStr | None = None

    def has_ended(self) -> bool:
        """Whether the status is one that must name a successor.

        Returns:
            True for deprecated and eol.
        """
        return self.status is not None and self.status.needs_replacement()


class AdvisorySource(Foreign):
    """One `advisory_sources` entry.

    Attributes:
        type: The source type; None when absent or outside the vocabulary.
        url: The endpoint or archive.
        ecosystem: The OSV ecosystem, for public OSV.
        authoritative: Whether it covers the tool itself; true when
            absent or not a boolean.
    """

    type: SourceType | None = None
    url: StrictStr | None = None
    ecosystem: StrictStr | None = None
    authoritative: StrictBool = True

    def covers_the_tool(self) -> bool:
        """Whether the entry is authoritative for the tool itself.

        Returns:
            False only when it says `authoritative: false`.
        """
        return self.authoritative

    def is_public_osv(self) -> bool:
        """Whether the entry is public OSV.

        Returns:
            True for type `osv`.
        """
        return self.type is SourceType.OSV

    def is_own(self) -> bool:
        """Whether the entry is the tool's own source, not public OSV.

        Returns:
            True for types `osv-internal` and `osv-local`; False when the
            type is absent or outside the vocabulary.
        """
        return self.type is not None and self.type.is_own()

    def lacks_an_ecosystem(self) -> bool:
        """Whether a query of the entry can't be scoped.

        Returns:
            True for public OSV that names no ecosystem.
        """
        return self.is_public_osv() and not self.ecosystem

    def misplaces_the_tool(self, ecosystem: str | None) -> bool:
        """Whether the entry claims the tool for an ecosystem it isn't in.

        An entry that covers only the dependency tree rightly names the
        ecosystem the dependencies come from, so it never does.

        Args:
            ecosystem: The one the tool is distributed in; None for none.

        Returns:
            True when an authoritative entry names another one.
        """
        return (
            self.covers_the_tool()
            and bool(self.ecosystem)
            and self.ecosystem != ecosystem
        )


class DescribedUpdateCheck(Foreign):
    """`update_check`: where the tool looks for its own updates.

    Attributes:
        url: The manifest's URL.
    """

    url: StrictStr | None = None


class Described(Foreign):
    """A `--describe` document.

    Attributes:
        schema_uri: Its `$schema`.
        schema_version: Its `schema_version`.
        identity: Who the tool is.
        support: Its lifecycle statement.
        advisory_sources: Where advisories against it are; None when
            absent or not a list.
        advisory_coverage: Whether any source covers the tool itself.
        update_check: Where it looks for updates.
        commands: Its commands that read, in its order.
    """

    schema_uri: StrictStr | None = Field(default=None, alias=SCHEMA_KEY)
    schema_version: StrictStr | None = None
    identity: Identity = Field(default_factory=Identity)
    support: Support | None = None
    advisory_sources: tuple[AdvisorySource, ...] | None = None
    advisory_coverage: Coverage = Coverage.AUTHORITATIVE
    update_check: DescribedUpdateCheck | None = None
    commands: tuple[DescribedCommand, ...] = ()

    @property
    def is_v2(self) -> bool:
        """Whether the document is describe-v2.

        Decided as MIRI-CLIX-001 says a linter decides it: by `$schema`,
        or by `schema_version` where the document declares no `$schema`.

        Returns:
            True for a describe-v2 document.
        """
        if self.schema_uri is not None:
            return DESCRIBE_V2_MARK in self.schema_uri
        return self.schema_version == DESCRIBE_V2_VERSION

    def support_block(self) -> Support:
        """The support block, for a rule that leaves its absence to another.

        Returns:
            The block; an empty one when the document has none.
        """
        return self.support or Support()

    def sources(self) -> tuple[AdvisorySource, ...]:
        """The advisory sources that read, in the document's order.

        Returns:
            The entries; empty when there is no array.
        """
        return self.advisory_sources or ()

    def declares_no_source(self) -> bool:
        """Whether the document gives no advisory source, readable or not.

        Returns:
            True when the array is absent or empty.
        """
        return not self.sources() and not self.dropped(FIELD_ADVISORY_SOURCES)

    def authorities(self) -> list[AdvisorySource]:
        """The advisory sources that cover the tool itself.

        Returns:
            Those entries, in the document's order.
        """
        return [source for source in self.sources() if source.covers_the_tool()]

    def disclaims_coverage(self) -> bool:
        """Whether the document says no source covers the tool itself.

        Returns:
            True for `advisory_coverage: none`.
        """
        return self.advisory_coverage is Coverage.NONE

    def moves_the_schema(self, previous: Described) -> bool:
        """Whether the document's `schema_version` differs from an earlier one's.

        Args:
            previous: The previous release's document.

        Returns:
            True when the two differ.
        """
        return self.schema_version != previous.schema_version

    def malformed(self) -> bool:
        """Whether a block the identity rules read isn't an object.

        Returns:
            True when identity, support or identity.build_info is there
            and isn't an object.
        """
        return (
            self.misread(FIELD_IDENTITY)
            or self.misread(FIELD_SUPPORT)
            or self.identity.misread(FIELD_BUILD_INFO)
        )

    def every_command(
        self,
        commands: tuple[DescribedCommand, ...] | None = None,
        parents: Surface = (),
    ) -> Iterator[tuple[str, DescribedCommand]]:
        """Each command and subcommand, depth first.

        Args:
            commands: One level's commands; the document's own when None.
            parents: The names above that level.

        Yields:
            The command's full path, space-separated, and its entry.
        """
        for command in self.commands if commands is None else commands:
            path = (*parents, command.name)
            yield " ".join(path), command
            yield from self.every_command(command.subcommands, path)

    def surfaces(self) -> set[Surface]:
        """Every command path and flag the document declares.

        Returns:
            The surfaces.
        """
        found: set[Surface] = set()
        for command in self.commands:
            found |= command.surfaces()
        return found

    def error_codes(self) -> list[str]:
        """The codes the commands declare, beyond the standard's five.

        Returns:
            Each code once, in first-seen order; empty for describe-v1.
        """
        if not self.is_v2:
            return []
        found = [
            code
            for command in self.commands
            for code in command.codes()
            if code not in STANDARD_CODES
        ]
        return list(dict.fromkeys(found))
