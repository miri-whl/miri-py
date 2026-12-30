"""The `--describe` introspection machinery (MIRI-CLI-015).

Generated from the same click command objects that drive `--help`, so
the described surface cannot drift from the real one (CLI Spec
section 2.3). The framework owns the document models and the click
traversal; the product supplies its identity, its annotations (what each
command writes, runs, reaches and raises) and its version through
`DescribeConfig`, the same injection idiom every other engine here uses.

The document is describe-v2: each command says whether it reaches off the
machine (`open_world`), whether it calls a language model (`uses_model`),
and which error codes it can raise. A v1 consumer reads it unchanged,
since v2 only adds fields. An MCP server serves the same document from
its `miri_describe` tool, built by `describe_artifact` from its tools
rather than from a click group, and says there whether a command line
ships beside it (`command_line`, MCP Conformance §3.2).
"""

from __future__ import annotations

from collections.abc import Callable, Mapping
from enum import StrEnum
from typing import Final

import click
from pydantic import BaseModel, ConfigDict, Field

from ..json_types import JsonObject
from .deprecations import DeprecatedSurface, DeprecationRecord, LifecycleStatus

#: The OSV query endpoint — ecosystem infrastructure, not product data.
OSV_QUERY_URL: Final[str] = "https://api.osv.dev/v1/query"
#: describe-v2's wire version. The schema pins it to an integer string and
#: tells v2 from v1 by it, since a document may not carry `$schema`.
DESCRIBE_SCHEMA_VERSION: Final[str] = "2"
#: The version a product reports when its source cannot say.
UNKNOWN_VERSION: Final[str] = "unknown"
#: What `support.status` says when a product declares nothing else.
SUPPORT_STATUS_ACTIVE: Final[str] = "active"
#: The field a server's describe document names its command-line twin in.
FIELD_COMMAND_LINE: Final[str] = "command_line"


class Distribution(StrEnum):
    """Which advisory and update defaults apply: `identity.distribution`'s enum.

    `open-source` names a product on a channel public OSV indexes, which
    its consumers query; `private` names one that serves its own
    OSV-format source (CLI Lifecycle §7 and §8). The licence and whether
    the source is public don't decide it.
    """

    OPEN_SOURCE = "open-source"
    PRIVATE = "private"


class FlagLifecycle(BaseModel):
    """Lifecycle block for a deprecated command or flag.

    Attributes:
        status: active, deprecated, or removed.
        deprecated_since: Release that deprecated the surface — MUST be
            present on a deprecated surface (MIRI-CLI-032).
        removed_in: Release that removes it.
        replacement: The surface to use instead.
    """

    model_config = ConfigDict(frozen=True)

    status: str = Field(default=LifecycleStatus.ACTIVE.value)
    deprecated_since: str | None = Field(default=None)
    removed_in: str | None = Field(default=None)
    replacement: str | None = Field(default=None)

    @classmethod
    def from_deprecation(cls, entry: DeprecatedSurface) -> FlagLifecycle:
        """Build a lifecycle block from a canonical deprecation record.

        Args:
            entry: The canonical record for the surface.

        Returns:
            The populated lifecycle block.
        """
        return cls(
            status=LifecycleStatus.DEPRECATED.value,
            deprecated_since=entry.deprecated_since or None,
            removed_in=entry.removed_in or None,
            replacement=entry.replacement or None,
        )


class DescribeFlag(BaseModel):
    """One flag of a described command (schema definition flag).

    Attributes:
        lifecycle: Present only when something about the flag is
            retiring. Emitted as an absent key otherwise, never null.
        destructive: The flag runs artifact code with the caller's
            privileges, or overwrites data.
        mutating: The flag makes the command modify project files.
        open_world: Passing the flag makes the command reach the network
            or a service off the machine.
    """

    model_config = ConfigDict(frozen=True)

    name: str = Field(default="")
    description: str = Field(default="")
    lifecycle: FlagLifecycle | None = Field(default=None)
    destructive: bool = Field(default=False)
    mutating: bool = Field(default=False)
    open_world: bool = Field(default=False)


class DescribeCommand(BaseModel):
    """One command of the described surface (schema definition command).

    Attributes:
        destructive: The command runs untrusted code or overwrites data,
            on every run or through one of its flags.
        mutating: The command's primary action writes project files.
        open_world: The command reaches the network or a service off the
            machine without any flag asking it to.
        uses_model: The command calls a language model. Written false
            rather than left out, since describe-v2 asks a tool that
            calls none to say so.
        error_codes: The codes the command can raise, in their published
            names.
    """

    model_config = ConfigDict(frozen=True)

    name: str = Field(default="")
    description: str = Field(default="")
    flags: list[DescribeFlag] = Field(default_factory=list)
    lifecycle: FlagLifecycle | None = Field(default=None)
    destructive: bool = Field(default=False)
    mutating: bool = Field(default=False)
    open_world: bool = Field(default=False)
    uses_model: bool = Field(default=False)
    error_codes: list[str] = Field(default_factory=list)


class DescribeIdentity(BaseModel):
    """The identity block: the join key for advisory/update lookups."""

    model_config = ConfigDict(frozen=True)

    purl: str = Field(default="")
    version: str = Field(default="")
    distribution: Distribution = Field(default=Distribution.OPEN_SOURCE)
    sbom: str | None = Field(default=None)

    @classmethod
    def from_config(cls, config: DescribeConfig, version: str) -> DescribeIdentity:
        """The identity a product declares, at one version.

        Args:
            config: The product's describe wiring.
            version: The version to name.

        Returns:
            The identity, with no `sbom` when the product publishes none.
        """
        return cls(
            purl=config.purl_template.format(version=version),
            version=version,
            distribution=config.distribution,
            sbom=config.sbom_template.format(version=version) or None,
        )


class AdvisorySource(BaseModel):
    """One advisory source (schema definition advisory_source)."""

    model_config = ConfigDict(frozen=True)

    type: str = Field(default="osv")
    # Required for `osv`, meaningless for an archive or an internal
    # endpoint, where None leaves it out of the document.
    ecosystem: str | None = Field(default="PyPI")
    url: str = Field(default=OSV_QUERY_URL)
    authoritative: bool = Field(default=True)


class DescribeSupport(BaseModel):
    """The support block (schema definition support).

    Attributes:
        status: Where the product is in its lifecycle.
        security_policy: Where to report a vulnerability; required by the
            schema when `advisory_coverage` is `none`, so the human channel
            is named where no machine one reaches.
    """

    model_config = ConfigDict(frozen=True)

    status: str = Field(default=SUPPORT_STATUS_ACTIVE)
    security_policy: str | None = Field(default=None)


class UpdateCheckPointer(BaseModel):
    """Pointer to the update-check mechanism (check-update emits its own doc)."""

    model_config = ConfigDict(frozen=True)

    type: str = Field(default="pypi-json")
    url: str = Field(default="")


class CommandLine(BaseModel):
    """The command-line twin a server's describe document names.

    Attributes:
        purl: The twin's purl: the join key between the two artifacts,
            the same identity the command line declares in its own
            `identity.purl`.
    """

    model_config = ConfigDict(frozen=True)

    purl: str


class DescribeDocument(BaseModel):
    """The full describe-v2 document.

    Attributes:
        command_line: Whether a command line ships beside the server that
            serves this document, and which one. Three states: a twin, set
            to None (no twin ships), or not set at all (the server has not
            said). Only a document an MCP server serves sets it; a command
            line's own `--describe` leaves it out.
    """

    model_config = ConfigDict(frozen=True)

    schema_version: str = Field(default=DESCRIBE_SCHEMA_VERSION)
    identity: DescribeIdentity = Field(default_factory=DescribeIdentity)
    support: DescribeSupport = Field(default_factory=DescribeSupport)
    advisory_sources: list[AdvisorySource] = Field(
        default_factory=lambda: [AdvisorySource()]
    )
    advisory_coverage: str | None = Field(default=None)
    update_check: UpdateCheckPointer = Field(default_factory=UpdateCheckPointer)
    commands: list[DescribeCommand] = Field(default_factory=list)
    command_line: CommandLine | None = Field(default=None)

    @classmethod
    def from_config(
        cls, config: DescribeConfig, commands: list[DescribeCommand], version: str
    ) -> DescribeDocument:
        """The document for these commands, under the product's identity.

        Args:
            config: The product's describe wiring.
            commands: What the artifact offers.
            version: The version to name.

        Returns:
            The document, saying nothing about a command-line twin.
        """
        return cls(
            identity=DescribeIdentity.from_config(config, version),
            support=DescribeSupport(security_policy=config.security_policy),
            update_check=config.update_check,
            advisory_sources=list(config.advisory_sources),
            advisory_coverage=config.advisory_coverage,
            commands=commands,
        )

    def as_document(self) -> JsonObject:
        """This document as `--describe` publishes it.

        Returns:
            The document, with every unset optional field left out, except
            a `command_line` set to None: that says no twin ships, which
            an absent field does not.
        """
        dumped: JsonObject = self.model_dump(mode="json", exclude_none=True)
        if FIELD_COMMAND_LINE in self.model_fields_set and self.command_line is None:
            dumped[FIELD_COMMAND_LINE] = None
        return dumped

    def authoritative_sources(self) -> list[AdvisorySource]:
        """The declared sources that speak for this artifact itself.

        Which sources count is this document's business. A caller
        filtering the list itself would be re-deciding what
        "authoritative" means, and MIRI-CLI-022's `advisory_coverage`
        turns on exactly that distinction — a source authoritative for a
        dependency is not authoritative for the artifact.

        Returns:
            The authoritative sources, empty when none is declared.
        """
        return [source for source in self.advisory_sources if source.authoritative]


def _command_flags(
    name: str,
    command: click.Command,
    config: DescribeConfig,
    record: DeprecationRecord,
) -> list[DescribeFlag]:
    """The flags a command accepts, from its live click parameters.

    Args:
        name: The command's name in the group, which a flag that writes
            only on some commands is listed under.
        command: The click command to describe.
        config: The product's describe wiring.
        record: The product's retiring-surface record.

    Returns:
        One entry per option, named by its longest spelling.
    """
    flags: list[DescribeFlag] = []
    for parameter in command.params:
        if not isinstance(parameter, click.Option):
            continue
        flag = max(parameter.opts, key=len)
        # A flag can carry a lifecycle of its own. describe-v2 has no
        # slot for retiring one CHOICE of an enumerated flag, so the
        # deprecation is attached here and the description says which
        # choice it is about — the flag itself keeps working.
        retiring = record.deprecation_on_flag(flag)
        flags.append(
            DescribeFlag(
                name=flag,
                description=_flag_description(parameter, retiring),
                lifecycle=(
                    FlagLifecycle.from_deprecation(retiring)
                    if retiring is not None
                    else None
                ),
                destructive=config.destroys_with(flag),
                mutating=config.writes_with(name, flag),
                open_world=config.reaches_out_with(flag),
            )
        )
    return flags


def _flag_description(
    parameter: click.Option, retiring: DeprecatedSurface | None
) -> str:
    """One flag's description, including any retiring choice.

    Args:
        parameter: The click option.
        retiring: A deprecation this flag carries, if any.

    Returns:
        The help text, with the deprecated choice and its replacement
        appended when one applies — the only place the schema leaves for
        saying that `--format json` is going while `--format` stays.
    """
    description = parameter.help or ""
    if retiring is None:
        return description
    note = (
        f"`{retiring.surface}` is deprecated since "
        f"{retiring.deprecated_since} and is removed in "
        f"{retiring.removed_in}; use `{retiring.replacement}`."
    )
    return f"{description} {note}".strip()


class DescribeConfig(BaseModel):
    """A product's describe wiring: identity, safety, and version.

    Attributes:
        purl_template: The product purl with a ``{version}`` slot.
        distribution: Which advisory and update defaults apply: public
            OSV, or the product's own source (`Distribution`).
        sbom_template: Where the release's SBOM is, with a ``{version}``
            slot; empty when the product publishes none.
        update_check: Where a consumer checks for a newer release.
        advisory_sources: The declared advisory sources.
        advisory_coverage: `none` when no source covers the product
            itself; None to leave the schema's default, `authoritative`.
        security_policy: Where to report a vulnerability.
        destructive_flags: Flags that make a command destructive: they
            run artifact code with the caller's privileges or overwrite
            data (MIRI-CLI-040).
        destructive_commands: Commands that are destructive on every
            run, whatever their flags: a build runs the project's own
            backend code. A command is also destructive when any of its
            flags is.
        mutating_flags: Flags that make a command write files
            (MIRI-CLI-041).
        command_mutating_flags: Flags that make only some commands write
            a file, by command: `--format` writes a report file on one
            command and only picks what is printed on another.
        mutating_commands: Commands whose primary action writes files.
        open_world_flags: Flags that make a command reach off the machine.
        open_world_commands: Commands that reach off the machine whatever
            their flags.
        model_commands: Commands that call a language model.
        error_codes: Each command's own error codes, in published names.
        shared_error_codes: The codes any command can raise, such as a
            usage error.
        version_provider: The same version source `--version` reads
            (MIRI-CLI-017 coherence).
    """

    model_config = ConfigDict(frozen=True, arbitrary_types_allowed=True)

    purl_template: str = Field(default="")
    distribution: Distribution = Field(default=Distribution.OPEN_SOURCE)
    sbom_template: str = Field(default="")
    update_check: UpdateCheckPointer = Field(default_factory=UpdateCheckPointer)
    advisory_sources: tuple[AdvisorySource, ...] = Field(
        default_factory=lambda: (AdvisorySource(),)
    )
    advisory_coverage: str | None = Field(default=None)
    security_policy: str | None = Field(default=None)
    destructive_flags: frozenset[str] = Field(default=frozenset())
    destructive_commands: frozenset[str] = Field(default=frozenset())
    mutating_flags: frozenset[str] = Field(default=frozenset())
    command_mutating_flags: Mapping[str, frozenset[str]] = Field(default_factory=dict)
    mutating_commands: frozenset[str] = Field(default=frozenset())
    open_world_flags: frozenset[str] = Field(default=frozenset())
    open_world_commands: frozenset[str] = Field(default=frozenset())
    model_commands: frozenset[str] = Field(default=frozenset())
    error_codes: Mapping[str, frozenset[str]] = Field(default_factory=dict)
    shared_error_codes: frozenset[str] = Field(default=frozenset())
    version_provider: Callable[[], str] = Field(default=lambda: UNKNOWN_VERSION)

    def writes_with(self, command: str, flag: str) -> bool:
        """Whether a flag makes a command write a file.

        Args:
            command: The command's name.
            flag: The flag's longest spelling.

        Returns:
            True when the flag writes on every command, or on this one.
        """
        return flag in self.mutating_flags or flag in self.command_mutating_flags.get(
            command, frozenset()
        )

    def destroys_with(self, flag: str) -> bool:
        """Whether a flag makes its command destructive.

        Args:
            flag: The flag's longest spelling.

        Returns:
            True when the flag is on the destructive list.
        """
        return flag in self.destructive_flags

    def reaches_out_with(self, flag: str) -> bool:
        """Whether a flag makes its command reach off the machine.

        Args:
            flag: The flag's longest spelling.

        Returns:
            True when the flag is on the open-world list.
        """
        return flag in self.open_world_flags

    def destroys(self, command: str) -> bool:
        """Whether a command is destructive on every run, whatever its flags.

        Args:
            command: The command's name.

        Returns:
            True when the command is on the destructive list.
        """
        return command in self.destructive_commands

    def writes(self, command: str) -> bool:
        """Whether writing files is a command's primary action.

        Args:
            command: The command's name.

        Returns:
            True when the command is on the mutating list.
        """
        return command in self.mutating_commands

    def reaches_out(self, command: str) -> bool:
        """Whether a command reaches off the machine, whatever its flags.

        Args:
            command: The command's name.

        Returns:
            True when the command is on the open-world list.
        """
        return command in self.open_world_commands

    def calls_a_model(self, command: str) -> bool:
        """Whether a command calls a language model.

        Args:
            command: The command's name.

        Returns:
            True when the command is on the model list.
        """
        return command in self.model_commands

    def codes_of(self, command: str) -> list[str]:
        """The error codes a command can raise.

        Args:
            command: The command's name.

        Returns:
            Its own codes and the ones every command shares, sorted.
        """
        return sorted(
            self.shared_error_codes | self.error_codes.get(command, frozenset())
        )

    def version(self) -> str:
        """The product's version, or `unknown` when its source cannot say.

        Returns:
            The version.
        """
        try:
            return self.version_provider()
        except Exception:
            return UNKNOWN_VERSION


def build_describe_document(
    group: click.Group,
    *,
    config: DescribeConfig,
    record: DeprecationRecord,
) -> JsonObject:
    """Build the introspection document from the live command group.

    Args:
        group: The root click group (the same object that renders
            --help).
        config: The product's describe wiring.
        record: The product's retiring-surface record.

    Returns:
        The describe-v2 document as a JSON-ready dict.
    """
    commands: list[DescribeCommand] = []
    for name in sorted(group.commands):
        command = group.commands[name]
        lifecycle = None
        deprecation = record.deprecation_for(name)
        if deprecation is not None:
            lifecycle = FlagLifecycle.from_deprecation(deprecation)
        flags = _command_flags(name, command, config, record)
        commands.append(
            DescribeCommand(
                name=name,
                description=command.get_short_help_str(limit=120),
                flags=flags,
                lifecycle=lifecycle,
                destructive=config.destroys(name)
                or any(flag.destructive for flag in flags),
                mutating=config.writes(name),
                open_world=config.reaches_out(name),
                uses_model=config.calls_a_model(name),
                error_codes=config.codes_of(name),
            )
        )

    return describe_artifact(config, commands).as_document()


def describe_artifact(
    config: DescribeConfig,
    commands: list[DescribeCommand],
    *,
    version: str | None = None,
) -> DescribeDocument:
    """A describe-v2 document for these commands, under the product's identity.

    `build_describe_document` passes a command line's commands, read off
    its click group; an MCP server passes its tools, from its own table,
    and sets `command_line` on the result.

    Args:
        config: The product's describe wiring.
        commands: What the artifact offers.
        version: The version, when the caller has read it already.

    Returns:
        The document, saying nothing about a command-line twin.
    """
    return DescribeDocument.from_config(
        config, commands, config.version() if version is None else version
    )
