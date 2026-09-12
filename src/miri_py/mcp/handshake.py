"""What this server answers `initialize` with (MCP §6.3).

Three nested dict literals in `server.py`, spelling the protocol's own
camelCase keys at the one site that built the handshake. The names are
MCP's and cannot change, which is the argument for declaring them once
with aliases rather than writing them inline.
"""

from __future__ import annotations

from typing import Final

from pydantic import BaseModel, ConfigDict, Field

from ..core.json_types import JsonObject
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


class ServerInfo(BaseModel):
    """Who is answering.

    Attributes:
        name: This server's name.
        version: Its version.
    """

    model_config = ConfigDict(frozen=True)

    name: str = Field(default=SERVER_NAME)
    version: str = Field(default=SERVER_VERSION)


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

    def as_document(self) -> JsonObject:
        """This result as the handshake sends it.

        Returns:
            The JSON-ready result object, under the protocol's names.
        """
        document: JsonObject = self.model_dump(by_alias=True, mode="json")
        return document
