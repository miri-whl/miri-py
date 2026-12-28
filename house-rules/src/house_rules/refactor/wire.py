"""The messages Pyrefly reads and writes, as frozen dataclasses.

Pyrefly speaks the language server protocol: JSON objects with camelCase names.
`encode` writes a dataclass as that JSON, and `Node` reads it back. No other
module handles a raw JSON value.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field, fields, is_dataclass
from enum import StrEnum
from pathlib import Path
from typing import Final
from urllib.parse import unquote, urlparse
from urllib.request import url2pathname

from house_rules.constants import TEXT_ENCODING

JSONRPC_VERSION: Final[str] = "2.0"
PYTHON: Final[str] = "python"


class RefactorError(Exception):
    """A question that can't be answered, worded for the person asking."""


class Method(StrEnum):
    """The protocol's names for what the commands send."""

    INITIALIZE = "initialize"
    INITIALIZED = "initialized"
    DID_OPEN = "textDocument/didOpen"
    FIND_SYMBOL = "workspace/symbol"
    REFERENCES = "textDocument/references"
    PREPARE_TREE = "textDocument/prepareTypeHierarchy"
    SUBTYPES = "typeHierarchy/subtypes"
    WILL_RENAME = "workspace/willRenameFiles"


@dataclass(frozen=True)
class Node:
    """One value in a message from Pyrefly, read by name.

    Attributes:
        value: The parsed JSON.
    """

    value: object = None

    @property
    def is_empty(self) -> bool:
        """Whether there is nothing here: null, or a name that wasn't sent.

        Returns:
            True when the value is None.
        """
        return self.value is None

    def at(self, *names: str) -> Node:
        """Follow names down through nested objects.

        Args:
            *names: Each object's field, outermost first.

        Returns:
            The value there, empty when a name is missing.
        """
        value = self.value
        for name in names:
            value = value.get(name) if isinstance(value, dict) else None
        return Node(value)

    def each(self) -> tuple[Node, ...]:
        """The items of a list.

        Returns:
            Its items, none when the value isn't a list.
        """
        if not isinstance(self.value, list):
            return ()
        return tuple(Node(item) for item in self.value)

    def named(self) -> tuple[tuple[str, Node], ...]:
        """The fields of an object.

        Returns:
            Each name with its value, none when the value isn't an object.
        """
        if not isinstance(self.value, dict):
            return ()
        return tuple((str(name), Node(item)) for name, item in self.value.items())

    def text(self) -> str:
        """The value as a string.

        Returns:
            The string.

        Raises:
            RefactorError: The value is something else.
        """
        if not isinstance(self.value, str):
            raise RefactorError(f"Pyrefly sent {self.value!r} where text belongs")
        return self.value

    def number(self) -> int:
        """The value as a whole number.

        Returns:
            The number.

        Raises:
            RefactorError: The value is something else.
        """
        if not isinstance(self.value, int):
            raise RefactorError(f"Pyrefly sent {self.value!r} where a number belongs")
        return self.value


def decode(body: bytes) -> Node:
    """Read one message.

    Args:
        body: Its JSON.

    Returns:
        The message.

    Raises:
        RefactorError: It isn't JSON.
    """
    try:
        return Node(json.loads(body))
    except ValueError as error:
        raise RefactorError(f"Pyrefly wrote JSON that doesn't read: {error}") from error


def encode(message: object) -> bytes:
    """Write one message.

    Args:
        message: A dataclass from this module.

    Returns:
        Its JSON.
    """
    return json.dumps(_plain(message)).encode(TEXT_ENCODING)


def _plain(value: object) -> object:
    """Turn a dataclass into what `json` can write.

    Args:
        value: A dataclass, a tuple of them, a `Node`, or a plain value.

    Returns:
        The same content as JSON's own types.
    """
    if isinstance(value, Node):
        return value.value
    if isinstance(value, tuple):
        return [_plain(item) for item in value]
    if is_dataclass(value):
        return {
            _camel(one.name): _plain(getattr(value, one.name)) for one in fields(value)
        }
    return value


def _camel(name: str) -> str:
    """A field's name as the protocol spells it.

    Args:
        name: The Python name, such as `text_document`.

    Returns:
        The protocol's name, such as `textDocument`.
    """
    first, *rest = name.split("_")
    return first + "".join(part.capitalize() for part in rest)


def path_of(uri: str) -> Path:
    """The file a URI names.

    Args:
        uri: A `file://` URI.

    Returns:
        Its path.
    """
    return Path(url2pathname(unquote(urlparse(uri).path)))


@dataclass(frozen=True, order=True)
class Position:
    """A place in a file, as the protocol counts it.

    Attributes:
        line: The line, from 0.
        character: The column, from 0, in UTF-16 units.
    """

    line: int
    character: int

    @classmethod
    def read(cls, node: Node) -> Position:
        """Read a place.

        Args:
            node: The place's JSON.

        Returns:
            The place.
        """
        return cls(node.at("line").number(), node.at("character").number())


@dataclass(frozen=True, order=True)
class Span:
    """The text between two places.

    Attributes:
        start: Where it starts.
        end: Where it ends; the character there is not part of it.
    """

    start: Position
    end: Position

    @classmethod
    def read(cls, node: Node) -> Span:
        """Read a span.

        Args:
            node: The span's JSON.

        Returns:
            The span.
        """
        return cls(Position.read(node.at("start")), Position.read(node.at("end")))


@dataclass(frozen=True, order=True)
class Place:
    """A line in a file, as a person counts it.

    Attributes:
        path: The file.
        line: The line, from 1.
    """

    path: Path
    line: int

    @classmethod
    def read(cls, node: Node) -> Place:
        """Read the place a location starts at.

        Args:
            node: The location's JSON.

        Returns:
            The place.
        """
        start = Span.read(node.at("range")).start
        return cls(path_of(node.at("uri").text()), start.line + 1)


@dataclass(frozen=True)
class TypeItem:
    """One class, as Pyrefly names it in a family tree.

    Attributes:
        name: The class.
        place: Where it is defined.
        sent: The item as it came. Pyrefly wants it back, unchanged, when asked
            for the classes below this one.
    """

    name: str
    place: Place
    sent: Node = field(compare=False, repr=False)

    @classmethod
    def read(cls, node: Node) -> TypeItem:
        """Read a class.

        Args:
            node: The item's JSON.

        Returns:
            The class.
        """
        return cls(node.at("name").text(), Place.read(node), node)


@dataclass(frozen=True)
class TextEdit:
    """One replacement.

    Attributes:
        span: The text to replace.
        text: What goes in its place.
    """

    span: Span
    text: str

    @classmethod
    def read(cls, node: Node) -> TextEdit:
        """Read a replacement.

        Args:
            node: The replacement's JSON.

        Returns:
            The replacement.
        """
        return cls(Span.read(node.at("range")), node.at("newText").text())


@dataclass(frozen=True)
class FileEdits:
    """The replacements in one file.

    Attributes:
        path: The file.
        edits: Its replacements. They never overlap.
    """

    path: Path
    edits: tuple[TextEdit, ...]

    @classmethod
    def read_all(cls, node: Node) -> tuple[FileEdits, ...]:
        """Read a workspace edit, in either form the protocol allows.

        Args:
            node: The workspace edit's JSON; empty when nothing changes.

        Returns:
            Each file that changes, sorted by path.

        Raises:
            RefactorError: It creates, renames or deletes a file, which this
                reader would otherwise drop without a word.
        """
        pairs = list(node.at("changes").named())
        for change in node.at("documentChanges").each():
            if not change.at("kind").is_empty:
                raise RefactorError(
                    f"Pyrefly wants to {change.at('kind').text()} a file, which "
                    "this command can't do"
                )
            uri = change.at("textDocument", "uri").text()
            pairs.append((uri, change.at("edits")))
        read = (
            cls(path_of(uri), tuple(TextEdit.read(edit) for edit in edits.each()))
            for uri, edits in pairs
        )
        return tuple(sorted((one for one in read if one.edits), key=lambda o: o.path))


@dataclass(frozen=True)
class NoFields:
    """An empty object, which means "the defaults" wherever the protocol takes one."""


@dataclass(frozen=True)
class Request:
    """A question.

    Attributes:
        id: The number its answer will carry.
        method: What is asked.
        params: The question's fields.
        jsonrpc: The message format's version.
    """

    id: int
    method: Method
    params: object
    jsonrpc: str = JSONRPC_VERSION


@dataclass(frozen=True)
class Notification:
    """A message that gets no answer.

    Attributes:
        method: What it says.
        params: Its fields.
        jsonrpc: The message format's version.
    """

    method: Method
    params: object
    jsonrpc: str = JSONRPC_VERSION


@dataclass(frozen=True)
class Answer:
    """Our answer to a question Pyrefly asks.

    Attributes:
        id: The question's own id.
        result: The answer.
        jsonrpc: The message format's version.
    """

    id: Node
    result: object = None
    jsonrpc: str = JSONRPC_VERSION


@dataclass(frozen=True)
class WorkspaceEditAbility:
    """How we take edits: as a list of documents."""

    document_changes: bool = True


@dataclass(frozen=True)
class FileOperationAbility:
    """That we ask before a file is renamed."""

    will_rename: bool = True


@dataclass(frozen=True)
class WorkspaceAbilities:
    """What we can do with the repo as a whole."""

    configuration: bool = True
    workspace_folders: bool = True
    workspace_edit: WorkspaceEditAbility = WorkspaceEditAbility()
    file_operations: FileOperationAbility = FileOperationAbility()


@dataclass(frozen=True)
class DocumentAbilities:
    """What we ask about one file."""

    references: NoFields = NoFields()
    type_hierarchy: NoFields = NoFields()


@dataclass(frozen=True)
class Abilities:
    """What we tell Pyrefly we can handle."""

    workspace: WorkspaceAbilities = WorkspaceAbilities()
    text_document: DocumentAbilities = DocumentAbilities()


@dataclass(frozen=True)
class Folder:
    """The repo.

    Attributes:
        uri: Its root.
        name: Its folder's name.
    """

    uri: str
    name: str


@dataclass(frozen=True)
class Introduction:
    """The first question: who we are and which repo this is about.

    Attributes:
        root_uri: The repo's root.
        workspace_folders: The repo, again, in the newer form.
        capabilities: What we can handle.
        process_id: Our process; None leaves it out.
    """

    root_uri: str
    workspace_folders: tuple[Folder, ...]
    capabilities: Abilities = Abilities()
    process_id: int | None = None


@dataclass(frozen=True)
class Document:
    """A file's identity.

    Attributes:
        uri: The file.
    """

    uri: str


@dataclass(frozen=True)
class OpenDocument:
    """A file and its text.

    Attributes:
        uri: The file.
        text: What it holds.
        language_id: Its language.
        version: Its version, which we never raise.
    """

    uri: str
    text: str
    language_id: str = PYTHON
    version: int = 1


@dataclass(frozen=True)
class Opened:
    """The news that a file is open.

    Attributes:
        text_document: The file.
    """

    text_document: OpenDocument


@dataclass(frozen=True)
class SymbolSearch:
    """A search for a name in the whole repo.

    Attributes:
        query: The name.
    """

    query: str


@dataclass(frozen=True)
class AtPosition:
    """A question about what stands at one place.

    Attributes:
        text_document: The file.
        position: The place.
    """

    text_document: Document
    position: Position


@dataclass(frozen=True)
class ReferenceContext:
    """Whether a search for uses counts the definition; ours doesn't."""

    include_declaration: bool = False


@dataclass(frozen=True)
class UsesOf(AtPosition):
    """A question about every use of what stands at one place.

    Attributes:
        context: What counts as a use.
    """

    context: ReferenceContext = ReferenceContext()


@dataclass(frozen=True)
class Below:
    """A question about the classes built on one class.

    Attributes:
        item: The class, as Pyrefly sent it.
    """

    item: Node


@dataclass(frozen=True)
class Rename:
    """One file's old and new names.

    Attributes:
        old_uri: Where it is.
        new_uri: Where it goes.
    """

    old_uri: str
    new_uri: str


@dataclass(frozen=True)
class Renames:
    """A question about what moving files would change.

    Attributes:
        files: The moves.
    """

    files: tuple[Rename, ...]
