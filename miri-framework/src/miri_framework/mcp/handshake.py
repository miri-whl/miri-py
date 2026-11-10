"""What this server answers `initialize` with (MCP §6.3).

Three nested dict literals in `server.py`, spelling the protocol's own
camelCase keys at the one site that built the handshake. The names are
MCP's and cannot change, which is the argument for declaring them once
with aliases rather than writing them inline.
"""

from __future__ import annotations

import os
from typing import Final

from pydantic import BaseModel, ConfigDict, Field

from ..json_types import JsonObject
from .envelope import SURFACE_VERSION

# Which MCP wire protocol this server speaks, and who it says it is.
PROTOCOL_VERSION: Final[str] = "2024-11-05"
SERVER_NAME: Final[str] = "miri-context"
SERVER_VERSION: Final[str] = "1.0"


class MiriCapability(BaseModel):
    """The MIRI extension block of the capabilities object.

    Attributes:
        surface_version: Which MCP surface this server implements. §6.3
            fixes this path, so the key is the protocol's, not ours.
    """

    model_config = ConfigDict(frozen=True)

    surface_version: str = Field(default=SURFACE_VERSION)


class ToolsCapability(BaseModel):
    """MCP's "tools are supported" marker.

    Serialises to `{}`, which is how the protocol says it: an absent
    key means tools are not supported, and a present empty object means
    they are. It was a `JsonObject` defaulting to empty —
    a dict that could only ever hold nothing, where the emptiness is
    the entire message. A model with no fields says that; a mapping
    invites a reader to wonder what goes in it.
    """

    model_config = ConfigDict(frozen=True)


class ServerCapabilities(BaseModel):
    """What this server advertises at handshake.

    Attributes:
        tools: Present and empty, which is how MCP says "tools are
            supported" — an absent key would say the opposite.
        miri: The MIRI extension block (§6.3).
    """

    model_config = ConfigDict(frozen=True)

    tools: ToolsCapability = Field(default_factory=ToolsCapability)
    miri: MiriCapability = Field(default_factory=MiriCapability)


#: The environment variable the plugin launcher sets to its own
#: version before it hands over. The launcher and the miri it starts
#: are installed separately: a host may cache the plugin and never
#: refresh it, and one reporter ran plugin 0.7.1 against a 0.10.7
#: checkout for seven weeks with nothing saying so, so two releases of
#: fixes aimed at the plugin never reached them (reported as C19).
PLUGIN_VERSION_ENV: Final[str] = "MIRI_PLUGIN_VERSION"

#: What the handshake says when the launcher set nothing, which is
#: what a miri started directly looks like. Not "unknown": nothing
#: launched it, so there is no plugin to have a version.
PLUGIN_ABSENT: Final[str] = ""


def plugin_version() -> str:
    """Which plugin launched this server, if one did.

    Args:
        None.

    Returns:
        The launcher's declared version, or an empty string when miri
        was started directly.
    """
    return os.environ.get(PLUGIN_VERSION_ENV, PLUGIN_ABSENT)


def plugin_is_stale(miri_version: str, declared: str = "") -> bool:
    """Whether the launcher is a different release from this miri.

    Args:
        miri_version: The serving family's own version. Passed in,
            because this package never imports the family that uses
            it.
        declared: The launcher's version. Read from the environment
            when not given.

    Returns:
        True when a plugin launched this server and its version is
        not this miri's. Compared for EQUALITY, not ordering: a plugin
        ahead of its miri is as much a mismatch as one behind, and
        guessing which is newer from two version strings is how a
        comparison invents an answer.
    """
    found = declared or plugin_version()
    return bool(found) and bool(miri_version) and found != miri_version


class ServerInfo(BaseModel):
    """Who is answering.

    Attributes:
        name: This server's name.
        version: Its version.
        miri_version: The miri release behind it, which is what a
            reader checks against a changelog. `version` is the
            surface's own and has sat at "1.0" across nine releases.
        plugin_version: The launcher's version, when a plugin started
            this server. Empty otherwise.
        plugin_mismatch: True when the two differ. Stated here rather
            than left for a reader to compare, because the whole
            failure was nobody comparing them.
    """

    model_config = ConfigDict(frozen=True, populate_by_name=True)

    name: str = Field(default=SERVER_NAME)
    version: str = Field(default=SERVER_VERSION)
    miri_version: str = Field(default="", alias="miriVersion")
    plugin_version: str = Field(default_factory=plugin_version, alias="pluginVersion")
    plugin_mismatch: bool = Field(default=False, alias="pluginMismatch")

    @classmethod
    def of(cls, miri_version: str) -> ServerInfo:
        """Who is answering, with the plugin comparison already made.

        Args:
            miri_version: The serving family's version.

        Returns:
            The block. The mismatch is computed here so no caller can
            set the two versions and forget the flag that compares
            them, which is the shape of defect this file keeps
            carrying comments about.
        """
        declared = plugin_version()
        return cls(
            miri_version=miri_version,
            plugin_version=declared,
            plugin_mismatch=plugin_is_stale(miri_version, declared),
        )


#: The one field name this module reads back out of its own
#: serialised form. Named rather than typed at the `pop`: a literal
#: in index position fails silently, so renaming the field would
#: leave the key in the payload with nothing raising.
_FIELD_INSTRUCTIONS: Final[str] = "instructions"


class InitializeResult(BaseModel):
    """The MCP `initialize` result (§6.3).

    Three nested dict literals with the protocol's own camelCase keys.
    The names are MCP's and cannot change, which is the argument for
    declaring them once with aliases rather than spelling them at the
    one site that builds the handshake.

    Attributes:
        protocol_version: Published as `protocolVersion`.
        capabilities: What the server supports.
        server_info: Published as `serverInfo`.
    """

    model_config = ConfigDict(frozen=True, populate_by_name=True)

    protocol_version: str = Field(default=PROTOCOL_VERSION, alias="protocolVersion")
    capabilities: ServerCapabilities = Field(default_factory=ServerCapabilities)
    server_info: ServerInfo = Field(default_factory=ServerInfo, alias="serverInfo")
    #: What a host shows its agent. A stale launcher is named here
    #: because `serverInfo` is a block an agent is not shown: a
    #: reporter ran a seven-week-old plugin against a current checkout
    #: and nothing told them (reported as C19).
    instructions: str = Field(default="")

    @classmethod
    def of(cls, miri_version: str) -> InitializeResult:
        """The handshake, with the plugin's version read and compared.

        Args:
            miri_version: The serving family's version.

        Returns:
            The result. Where the launcher is a different release from
            this miri, `instructions` says so and names both.
        """
        info = ServerInfo.of(miri_version)
        note = (
            f"The miri plugin that started this server is version "
            f"{info.plugin_version}, and the miri it started is "
            f"{info.miri_version}. A host may serve a cached copy of the "
            f"plugin: refresh it, or treat anything the plugin itself "
            f"does as being at {info.plugin_version}."
            if info.plugin_mismatch
            else ""
        )
        return cls(server_info=info, instructions=note)

    def as_document(self) -> JsonObject:
        """This result as the handshake sends it.

        Returns:
            The JSON-ready result object, under the protocol's names.
        """
        document: JsonObject = self.model_dump(by_alias=True, mode="json")
        if not self.instructions:
            # Absent, not empty. A host that renders the key would show
            # an empty instruction block where there is nothing to say.
            document.pop(_FIELD_INSTRUCTIONS, None)
        return document
