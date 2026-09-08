"""The `--describe` introspection document (MIRI-CLI-015).

Generated from the same click command objects that drive `--help`, so the
described surface cannot drift from the real one (CLI Spec §2.3), and from
the same version source as `--version` (MIRI-CLI-017 coherence). The
document validates against the standard's cli-describe-v1.json.
"""

from __future__ import annotations

from typing import Final

import click
from pydantic import BaseModel, ConfigDict, Field

from ..constants.files import ProjectDirectory
from ..core.version_manager import VersionManager
from .deprecations import (
    DeprecatedSurface,
    LifecycleStatus,
    deprecation_for,
    deprecation_on_flag,
)
from .output import SCHEMA_VERSION

PURL_TEMPLATE: Final[str] = "pkg:pypi/miri-py@{version}"
OSV_QUERY_URL: Final[str] = "https://api.osv.dev/v1/query"
PYPI_JSON_URL: Final[str] = "https://pypi.org/pypi/miri-py/json"

# Deprecated surfaces come from the canonical record so `--describe` and
# `changelog` can never disagree (MIRI-CLI-031/032/036).

# Machine-readable safety annotations (MIRI-CLI-040/041): flags that run
# artifact code with the caller's privileges, flags that modify the
# project, and commands whose primary action writes files. Emitted only
# once the vendored cli-describe-v1 schema declares the fields (it is
# additionalProperties:false today) — feature-detected at build time so
# the upstream schema change lights them up with no code change here.
DESTRUCTIVE_FLAGS: Final[frozenset] = frozenset({"--execute"})
MUTATING_FLAGS: Final[frozenset] = frozenset({"--fix-auto"})
MUTATING_COMMANDS: Final[frozenset] = frozenset(
    {"init", "generate", "build", "upgrade-metadata"}
)
FIELD_DESTRUCTIVE: Final[str] = "destructive"
FIELD_MUTATING: Final[str] = "mutating"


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
        destructive: The flag runs artifact code with the caller's privileges.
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
        destructive: Some flag of the command runs artifact code.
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
    distribution: str = Field(default="open-source")


class AdvisorySource(BaseModel):
    """One advisory source (schema definition advisory_source)."""

    model_config = ConfigDict(frozen=True)

    type: str = Field(default="osv")
    ecosystem: str = Field(default="PyPI")
    url: str = Field(default=OSV_QUERY_URL)
    authoritative: bool = Field(default=True)


class UpdateCheckPointer(BaseModel):
    """Pointer to the update-check mechanism (check-update emits its own doc)."""

    model_config = ConfigDict(frozen=True)

    type: str = Field(default="pypi-json")
    url: str = Field(default=PYPI_JSON_URL)


class DescribeDocument(BaseModel):
    """The full cli-describe-v1 document."""

    model_config = ConfigDict(frozen=True)

    schema_version: str = Field(default=SCHEMA_VERSION)
    identity: DescribeIdentity = Field(default_factory=DescribeIdentity)
    support: dict[str, str] = Field(default_factory=lambda: {"status": "active"})
    advisory_sources: list[AdvisorySource] = Field(
        default_factory=lambda: [AdvisorySource()]
    )
    update_check: UpdateCheckPointer = Field(default_factory=UpdateCheckPointer)
    commands: list[DescribeCommand] = Field(default_factory=list)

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


def _command_flags(command: click.Command) -> list[DescribeFlag]:
    """The flags a command accepts, from its live click parameters.

    Args:
        command: The click command to describe.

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
        retiring = deprecation_on_flag(name)
        flags.append(
            DescribeFlag(
                name=name,
                description=_flag_description(parameter, retiring),
                lifecycle=(
                    FlagLifecycle.from_deprecation(retiring)
                    if retiring is not None
                    else None
                ),
                destructive=name in DESTRUCTIVE_FLAGS,
                mutating=name in MUTATING_FLAGS,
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


def _schema_declares_safety_fields() -> bool:
    """Whether the vendored cli-describe-v1 schema declares destructive/mutating.

    Returns:
        True once the upstream schema's flag definition carries the
        safety fields; False while it is additionalProperties:false
        without them (emitting the fields then would fail our own
        validation gate).
    """
    import json
    from importlib import resources

    try:
        schema = json.loads(
            (
                resources.files("miri_py")
                / ProjectDirectory.SCHEMAS
                / "cli-describe-v1.json"
            ).read_text()
        )
    except (OSError, ValueError):
        return False
    return _declares_safety_fields(schema)


def _declares_safety_fields(schema: dict) -> bool:
    """Whether a cli-describe schema declares the destructive field on flags.

    Draft-07 spells the definition block ``definitions``; newer drafts
    use ``$defs``. Both are read — reading only ``$defs`` left the
    detector dead against the real Draft-07 schema (round-4, CLI Author).

    Args:
        schema: The parsed cli-describe-v1 schema document.

    Returns:
        True when the flag definition declares the destructive field.
    """
    definitions = schema.get("definitions", {}) or schema.get("$defs", {})
    flag_properties = definitions.get("flag", {}).get("properties", {})
    return FIELD_DESTRUCTIVE in flag_properties


def _strip_safety_fields(document: dict) -> dict:
    """Remove destructive/mutating from a document the schema cannot accept.

    Args:
        document: The dumped cli-describe-v1 document.

    Returns:
        The same document with safety annotations removed from every
        command and flag entry.
    """
    for command in document.get("commands", []):
        command.pop(FIELD_DESTRUCTIVE, None)
        command.pop(FIELD_MUTATING, None)
        for flag in command.get("flags", []):
            flag.pop(FIELD_DESTRUCTIVE, None)
            flag.pop(FIELD_MUTATING, None)
    return document


def build_describe_document(group: click.Group) -> dict:
    """Build the introspection document from the live command group.

    Args:
        group: The root click group (the same object that renders --help).

    Returns:
        The cli-describe-v1 document as a JSON-ready dict.
    """
    try:
        version = VersionManager.get_version()
    except Exception:
        version = "unknown"

    commands: list[DescribeCommand] = []
    for name in sorted(group.commands):
        command = group.commands[name]
        lifecycle = None
        deprecation = deprecation_for(name)
        if deprecation is not None:
            lifecycle = FlagLifecycle.from_deprecation(deprecation)
        flags = _command_flags(command)
        commands.append(
            DescribeCommand(
                name=name,
                description=command.get_short_help_str(limit=120),
                flags=flags,
                lifecycle=lifecycle,
                destructive=any(flag.destructive for flag in flags),
                mutating=name in MUTATING_COMMANDS,
            )
        )

    document = DescribeDocument(
        identity=DescribeIdentity(
            purl=PURL_TEMPLATE.format(version=version),
            version=version,
        ),
        commands=commands,
    )
    dumped = document.model_dump(mode="json", exclude_none=True)
    if not _schema_declares_safety_fields():
        dumped = _strip_safety_fields(dumped)
    return dumped
