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

from ..core.version_manager import VersionManager
from .output import SCHEMA_VERSION

PURL_TEMPLATE: Final[str] = "pkg:pypi/miri-py@{version}"
OSV_QUERY_URL: Final[str] = "https://api.osv.dev/v1/query"
PYPI_JSON_URL: Final[str] = "https://pypi.org/pypi/miri-py/json"

# Commands whose surface is deprecated get an honest lifecycle block.
DEPRECATED_COMMANDS: Final[dict[str, str]] = {
    # command name → replacement surface
    "lint": "score",
}


class FlagLifecycle(BaseModel):
    """Lifecycle block for a deprecated command or flag."""

    model_config = ConfigDict(frozen=True)

    status: str = Field(default="active")
    replacement: str | None = Field(default=None)


class DescribeFlag(BaseModel):
    """One flag of a described command (schema definition flag)."""

    model_config = ConfigDict(frozen=True)

    name: str = Field(default="")
    description: str = Field(default="")


class DescribeCommand(BaseModel):
    """One command of the described surface (schema definition command)."""

    model_config = ConfigDict(frozen=True)

    name: str = Field(default="")
    description: str = Field(default="")
    flags: list[DescribeFlag] = Field(default_factory=list)
    lifecycle: FlagLifecycle | None = Field(default=None)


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
        flags.append(DescribeFlag(name=name, description=(parameter.help or "")))
    return flags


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
        if name in DEPRECATED_COMMANDS:
            lifecycle = FlagLifecycle(
                status="deprecated", replacement=DEPRECATED_COMMANDS[name]
            )
        commands.append(
            DescribeCommand(
                name=name,
                description=command.get_short_help_str(limit=120),
                flags=_command_flags(command),
                lifecycle=lifecycle,
            )
        )

    document = DescribeDocument(
        identity=DescribeIdentity(
            purl=PURL_TEMPLATE.format(version=version),
            version=version,
        ),
        commands=commands,
    )
    return document.model_dump(mode="json", exclude_none=True)
