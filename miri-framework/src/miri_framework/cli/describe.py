"""The `--describe` introspection machinery (MIRI-CLI-015).

Generated from the same click command objects that drive `--help`, so
the described surface cannot drift from the real one (CLI Spec
section 2.3). The framework owns the document models, the click
traversal, and the safety-field feature detection; the product supplies
its identity, its safety annotations, its version, and its vendored
schema through `DescribeConfig` — the same injection idiom every other
engine here uses.
"""

from __future__ import annotations

from collections.abc import Callable
from enum import StrEnum
from typing import Final

import click
from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    ValidationError,
)

from ..json_types import JsonObject
from .deprecations import DeprecatedSurface, DeprecationRecord, LifecycleStatus
from .output import SCHEMA_VERSION

#: The OSV query endpoint — ecosystem infrastructure, not product data.
OSV_QUERY_URL: Final[str] = "https://api.osv.dev/v1/query"

# Where a JSON Schema keeps the flag definition this reads.
SCHEMA_DEFINITION_FLAG: Final[str] = "flag"
SCHEMA_KEY_PROPERTIES: Final[str] = "properties"

# `__all__` is pydantic's own spelling for "every item of this sequence".
EVERY_ITEM: Final[str] = "__all__"
FIELD_COMMANDS: Final[str] = "commands"
FIELD_FLAGS: Final[str] = "flags"
FIELD_DESTRUCTIVE: Final[str] = "destructive"
FIELD_MUTATING: Final[str] = "mutating"
#: What `support.status` says when a product declares nothing else.
SUPPORT_STATUS_ACTIVE: Final[str] = "active"


class Distribution(StrEnum):
    """How a CLI is licensed and shipped: `identity.distribution`'s enum."""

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
    """

    model_config = ConfigDict(frozen=True)

    name: str = Field(default="")
    description: str = Field(default="")
    lifecycle: FlagLifecycle | None = Field(default=None)
    destructive: bool = Field(default=False)
    mutating: bool = Field(default=False)


class DescribeCommand(BaseModel):
    """One command of the described surface (schema definition command).

    Attributes:
        destructive: The command runs untrusted code or overwrites data,
            on every run or through one of its flags.
        mutating: The command's primary action writes project files.
    """

    model_config = ConfigDict(frozen=True)

    name: str = Field(default="")
    description: str = Field(default="")
    flags: list[DescribeFlag] = Field(default_factory=list)
    lifecycle: FlagLifecycle | None = Field(default=None)
    destructive: bool = Field(default=False)
    mutating: bool = Field(default=False)


class DescribeIdentity(BaseModel):
    """The identity block: the join key for advisory/update lookups."""

    model_config = ConfigDict(frozen=True)

    purl: str = Field(default="")
    version: str = Field(default="")
    distribution: Distribution = Field(default=Distribution.OPEN_SOURCE)
    sbom: str | None = Field(default=None)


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


class SchemaDefinitions(BaseModel):
    """The definition block of a JSON Schema, under either spelling.

    Draft-07 spells it `definitions`; newer drafts use `$defs`. Reading
    only `$defs` left the safety-field detector dead against the real
    Draft-07 schema, which is why both are read here rather than at the
    one call site that happens to need it today.

    Attributes:
        definitions: The Draft-07 block.
        defs: The block newer drafts use.
    """

    model_config = ConfigDict(frozen=True, extra="ignore", populate_by_name=True)

    definitions: JsonObject = Field(default_factory=dict)
    defs: JsonObject = Field(default_factory=dict, alias="$defs")

    @classmethod
    def of(cls, schema: JsonObject) -> SchemaDefinitions:
        """The definition block of one schema document.

        Args:
            schema: The parsed schema.

        Returns:
            The block, empty when the document declares neither
            spelling or declares one of the wrong shape.
        """
        try:
            return cls.model_validate(schema)
        except ValidationError:
            return cls()

    def named(self, name: str) -> JsonObject:
        """One named definition, under whichever spelling carries it.

        Args:
            name: The definition name, e.g. "flag".

        Returns:
            The definition, or an empty mapping when absent.
        """
        block = self.definitions or self.defs
        entry = block.get(name)
        return entry if isinstance(entry, dict) else {}

    def flag_properties(self) -> JsonObject:
        """The properties the `flag` definition declares.

        Returns:
            The property map, empty when the schema declares no flag
            definition or no properties on it.
        """
        properties = self.named(SCHEMA_DEFINITION_FLAG).get(SCHEMA_KEY_PROPERTIES)
        return properties if isinstance(properties, dict) else {}


class DescribeDocument(BaseModel):
    """The full cli-describe-v1 document."""

    model_config = ConfigDict(frozen=True)

    schema_version: str = Field(default=SCHEMA_VERSION)
    identity: DescribeIdentity = Field(default_factory=DescribeIdentity)
    support: DescribeSupport = Field(default_factory=DescribeSupport)
    advisory_sources: list[AdvisorySource] = Field(
        default_factory=lambda: [AdvisorySource()]
    )
    advisory_coverage: str | None = Field(default=None)
    update_check: UpdateCheckPointer = Field(default_factory=UpdateCheckPointer)
    commands: list[DescribeCommand] = Field(default_factory=list)

    def as_document(self, *, with_safety: bool) -> JsonObject:
        """This document as `miri describe` publishes it.

        Args:
            with_safety: Whether the vendored schema declares the
                `destructive` and `mutating` annotations. While it does
                not, emitting them fails our own validation gate, so
                they are excluded at the dump.

        Returns:
            The document.
        """
        if with_safety:
            dumped: JsonObject = self.model_dump(mode="json", exclude_none=True)
            return dumped
        withheld: JsonObject = self.model_dump(
            mode="json",
            exclude_none=True,
            exclude={
                FIELD_COMMANDS: {
                    EVERY_ITEM: {
                        FIELD_DESTRUCTIVE: True,
                        FIELD_MUTATING: True,
                        FIELD_FLAGS: {
                            EVERY_ITEM: {
                                FIELD_DESTRUCTIVE: True,
                                FIELD_MUTATING: True,
                            }
                        },
                    }
                }
            },
        )
        return withheld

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
    command: click.Command, config: DescribeConfig, record: DeprecationRecord
) -> list[DescribeFlag]:
    """The flags a command accepts, from its live click parameters.

    Args:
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
        name = max(parameter.opts, key=len)
        # A flag can carry a lifecycle of its own. cli-describe-v1 has no
        # slot for retiring one CHOICE of an enumerated flag, so the
        # deprecation is attached here and the description says which
        # choice it is about — the flag itself keeps working.
        retiring = record.deprecation_on_flag(name)
        flags.append(
            DescribeFlag(
                name=name,
                description=_flag_description(parameter, retiring),
                lifecycle=(
                    FlagLifecycle.from_deprecation(retiring)
                    if retiring is not None
                    else None
                ),
                destructive=name in config.destructive_flags,
                mutating=name in config.mutating_flags,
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


def declares_safety_fields(schema: dict) -> bool:
    """Whether a cli-describe schema declares the destructive field on flags.

    Draft-07 spells the definition block ``definitions``; newer drafts
    use ``$defs``. Both are read — reading only ``$defs`` left the
    detector dead against the real Draft-07 schema (round-4, CLI Author).

    Args:
        schema: The parsed cli-describe-v1 schema document.

    Returns:
        True when the flag definition declares the destructive field.
    """
    return FIELD_DESTRUCTIVE in SchemaDefinitions.of(schema).flag_properties()


class DescribeConfig(BaseModel):
    """A product's describe wiring: identity, safety, and version.

    Attributes:
        purl_template: The product purl with a ``{version}`` slot.
        distribution: How the product is licensed and shipped.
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
        mutating_commands: Commands whose primary action writes files.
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
    mutating_commands: frozenset[str] = Field(default=frozenset())
    version_provider: Callable[[], str] = Field(default=lambda: "unknown")


def build_describe_document(
    group: click.Group,
    *,
    config: DescribeConfig,
    record: DeprecationRecord,
    with_safety: bool,
) -> dict:
    """Build the introspection document from the live command group.

    Args:
        group: The root click group (the same object that renders
            --help).
        config: The product's describe wiring.
        record: The product's retiring-surface record.
        with_safety: Whether the product's vendored cli-describe schema
            declares the safety annotations (feature-detected by the
            caller so its tests can steer it).

    Returns:
        The cli-describe-v1 document as a JSON-ready dict.
    """
    try:
        version = config.version_provider()
    except Exception:
        version = "unknown"

    commands: list[DescribeCommand] = []
    for name in sorted(group.commands):
        command = group.commands[name]
        lifecycle = None
        deprecation = record.deprecation_for(name)
        if deprecation is not None:
            lifecycle = FlagLifecycle.from_deprecation(deprecation)
        flags = _command_flags(command, config, record)
        commands.append(
            DescribeCommand(
                name=name,
                description=command.get_short_help_str(limit=120),
                flags=flags,
                lifecycle=lifecycle,
                destructive=name in config.destructive_commands
                or any(flag.destructive for flag in flags),
                mutating=name in config.mutating_commands,
            )
        )

    document = DescribeDocument(
        identity=DescribeIdentity(
            purl=config.purl_template.format(version=version),
            version=version,
            distribution=config.distribution,
            sbom=config.sbom_template.format(version=version) or None,
        ),
        support=DescribeSupport(security_policy=config.security_policy),
        update_check=config.update_check,
        advisory_sources=list(config.advisory_sources),
        advisory_coverage=config.advisory_coverage,
        commands=commands,
    )
    # The safety annotations are dropped at the dump rather than popped
    # back out of the document afterwards: the old pass walked `commands`
    # and each command's `flags` with string keys, so it silently did
    # nothing if either were ever renamed — and the document it was
    # sanitising is the one that then gets schema-validated.
    return document.as_document(with_safety=with_safety)
