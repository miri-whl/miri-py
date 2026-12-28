"""Who wrote the text in each content block a tool returns (MCP Conformance §5.2).

Every content block carries `_meta["miri-whl.github.io/origin"]`, an
object whose `author` is `server`, `project` or `third-party`, with a
`source` wherever the author is not the server (MIRI-MCP-006, a MUST).
The marker is on the server's own blocks too: a consumer that finds no
marker would otherwise not know whether the server wrote the words or
never asked itself who did.

A block has one author. A document the server renders can still hold a
few strings it copied out of the project, such as a wheel's summary in
the score report's `artifact`. Those strings leave the server's block for
blocks of their own, marked with the file they came from, and the
server's block keeps a pointer in their place. The structured content is
the whole document, untouched, so a client that reads it parses the same
fields it always did.

Nothing here imports the MCP SDK: the server turns these blocks into the
SDK's content types.
"""

from __future__ import annotations

import json
from enum import StrEnum
from typing import Final

from pydantic import BaseModel, ConfigDict, Field, model_validator

from ..json_types import JsonObject

#: The `_meta` key the standard names for the marker.
ORIGIN_KEY: Final[str] = "miri-whl.github.io/origin"
#: What the server's block says where a relayed string was.
RELAYED_POINTER: Final[str] = "[relayed in content block {index}]"
ERROR_SOURCE_REQUIRED: Final[str] = (
    "text the {author} wrote must name the path or URL it came from"
)
ERROR_SOURCE_FORBIDDEN: Final[str] = "text the server wrote names no source"


class Author(StrEnum):
    """Who wrote a block's text, in the standard's three values."""

    #: The server's own rendering of its own state.
    SERVER = "server"
    #: Text from under the workspace: a README, a docstring, a wheel's
    #: metadata.
    PROJECT = "project"
    #: Anything else the server fetched or was handed.
    THIRD_PARTY = "third-party"


class Origin(BaseModel):
    """The origin marker one block carries.

    Attributes:
        author: Who wrote the block's text.
        source: The workspace-relative path or URL the text came from;
            present exactly when the author is not the server.
    """

    model_config = ConfigDict(frozen=True)

    author: Author
    source: str | None = None

    @model_validator(mode="after")
    def _source_matches_author(self) -> Origin:
        """Hold `source` to the author, as the standard's table does.

        Returns:
            The marker.

        Raises:
            ValueError: When relayed text names no source, or the
                server's own text names one.
        """
        if self.author is Author.SERVER and self.source is not None:
            raise ValueError(ERROR_SOURCE_FORBIDDEN)
        if self.author is not Author.SERVER and not self.source:
            raise ValueError(ERROR_SOURCE_REQUIRED.format(author=self.author.value))
        return self

    def as_meta(self) -> JsonObject:
        """The block's `_meta` object.

        Returns:
            The marker under its key, with `source` left out for the server.
        """
        marker: JsonObject = self.model_dump(mode="json", exclude_none=True)
        return {ORIGIN_KEY: marker}


#: The marker on every block the server writes.
SERVER_ORIGIN: Final[Origin] = Origin(author=Author.SERVER)


class Relayed(BaseModel):
    """A string in a document that the server copied from somewhere else.

    Attributes:
        text: The string, as the project or the third party wrote it.
        origin: Who wrote it and where it came from.
    """

    model_config = ConfigDict(frozen=True)

    text: str
    origin: Origin

    def as_block(self) -> TextBlock:
        """This string as a content block of its own.

        Returns:
            The block, marked with who wrote it.
        """
        return TextBlock(text=self.text, origin=self.origin)


class Relaying(BaseModel):
    """A document split by author: the server's rendering and the strings it relays.

    Attributes:
        rendered: The document as the server's block shows it, with
            `relayed_pointer(n)` where the n-th relayed string was.
        relayed: The relayed strings, in pointer order from 1.
    """

    model_config = ConfigDict(frozen=True)

    rendered: JsonObject
    relayed: tuple[Relayed, ...]


class TextBlock(BaseModel):
    """One text content block and its marker.

    Attributes:
        text: What the block says.
        origin: Who wrote it.
    """

    model_config = ConfigDict(frozen=True)

    text: str
    origin: Origin = Field(default=SERVER_ORIGIN)


def relayed_pointer(index: int) -> str:
    """What the server's block says in place of a relayed string.

    Args:
        index: The relayed string's position among the blocks after the
            server's, from 1.

    Returns:
        The pointer.
    """
    return RELAYED_POINTER.format(index=index)


def blocks(document: JsonObject, relaying: Relaying | None = None) -> list[TextBlock]:
    """A document's content blocks: the server's rendering, then each relayed string.

    Args:
        document: The document the tool returns as its structured content.
        relaying: How it splits by author; None when the server wrote all
            of it.

    Returns:
        The server's block first, holding the document as JSON, with a
        pointer where each relayed string was, then one block per relayed
        string, marked with its author and source.
    """
    if relaying is None:
        return [TextBlock(text=json.dumps(document))]
    return [
        TextBlock(text=json.dumps(relaying.rendered)),
        *(item.as_block() for item in relaying.relayed),
    ]
