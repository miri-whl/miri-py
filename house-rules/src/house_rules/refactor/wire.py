"""The messages Pyrefly reads and writes, as frozen dataclasses.

Pyrefly speaks the language server protocol: JSON objects with camelCase names.
`house_rules.jsonio` writes a dataclass as that JSON, and its `Node` reads it
back.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import StrEnum
from pathlib import Path
from typing import Final
from urllib.parse import unquote, urlparse
from urllib.request import url2pathname

from house_rules.jsonio import Message, Node, NoFields, ToolError

JSONRPC_VERSION: Final[str] = "2.0"
PYTHON: Final[str] = "python"


class RefactorError(ToolError):
    """A question that can't be answered, worded for the person asking."""


class Method(StrEnum):
    """The protocol's names for what the commands send."""

    INITIALIZE = "initialize"
    INITIALIZED = "initialized"
    DID_OPEN = "textDocument/didOpen"
    FIND_SYMBOL = "workspace/symbol"
    REFERENCES = "textDocument/references"
    DEFINITION = "textDocument/definition"
    PREPARE_TREE = "textDocument/prepareTypeHierarchy"
    SUBTYPES = "typeHierarchy/subtypes"
    SUPERTYPES = "typeHierarchy/supertypes"
    WILL_RENAME = "workspace/willRenameFiles"


def path_of(uri: str) -> Path:
    """The file a URI names.

    Args:
        uri: A `file://` URI.

    Returns:
        Its path.
    """
    return Path(url2pathname(unquote(urlparse(uri).path)))


@dataclass(frozen=True, order=True)
class Position(Message):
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

    @property
    def line_number(self) -> int:
        """The line, as a person counts it.

        Returns:
            The line, from 1.
        """
        return self.line + 1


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
        return cls(path_of(node.at("uri").text()), start.line_number)


@dataclass(frozen=True)
class Landmark:
    """A name a file defines, which a finished index must hold.

    Attributes:
        path: The file.
        name: The name, without its class.
    """

    path: Path
    name: str


@dataclass(frozen=True, order=True)
class Spot:
    """A place in a file, to the column.

    Attributes:
        path: The file.
        position: The place in it.
    """

    path: Path
    position: Position

    @property
    def line(self) -> int:
        """The line, as a person counts it.

        Returns:
            The line, from 1.
        """
        return self.position.line_number

    @classmethod
    def read_all(cls, node: Node) -> frozenset[Spot]:
        """Read where each location in an answer starts.

        Args:
            node: A location, a list of them, or nothing.

        Returns:
            The places.
        """
        given = node.each() if node.at("uri").is_empty else (node,)
        return frozenset(
            cls(path_of(one.at("uri").text()), Span.read(one.at("range")).start)
            for one in given
        )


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
        pairs = list(node.at("changes").named().items())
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
class Request(Message):
    """A question.

    Attributes:
        id: The number its answer will carry.
        method: What is asked.
        params: The question's fields.
        jsonrpc: The message format's version.
    """

    id: int
    method: Method
    params: Message
    jsonrpc: str = JSONRPC_VERSION


@dataclass(frozen=True)
class Notification(Message):
    """A message that gets no answer.

    Attributes:
        method: What it says.
        params: Its fields.
        jsonrpc: The message format's version.
    """

    method: Method
    params: Message
    jsonrpc: str = JSONRPC_VERSION


@dataclass(frozen=True)
class Answer(Message):
    """Our answer to a question Pyrefly asks.

    Attributes:
        id: The question's own id.
        result: The answer.
        jsonrpc: The message format's version.
    """

    id: Node
    result: tuple[Message, ...] | None = None
    jsonrpc: str = JSONRPC_VERSION


@dataclass(frozen=True)
class WorkspaceEditAbility(Message):
    """How we take edits: as a list of documents."""

    document_changes: bool = True


@dataclass(frozen=True)
class FileOperationAbility(Message):
    """That we ask before a file is renamed."""

    will_rename: bool = True


@dataclass(frozen=True)
class WorkspaceAbilities(Message):
    """What we can do with the repo as a whole."""

    configuration: bool = True
    workspace_folders: bool = True
    workspace_edit: WorkspaceEditAbility = WorkspaceEditAbility()
    file_operations: FileOperationAbility = FileOperationAbility()


@dataclass(frozen=True)
class DocumentAbilities(Message):
    """What we ask about one file."""

    references: NoFields = NoFields()
    type_hierarchy: NoFields = NoFields()


@dataclass(frozen=True)
class Abilities(Message):
    """What we tell Pyrefly we can handle."""

    workspace: WorkspaceAbilities = WorkspaceAbilities()
    text_document: DocumentAbilities = DocumentAbilities()


@dataclass(frozen=True)
class Folder(Message):
    """The repo.

    Attributes:
        uri: Its root.
        name: Its folder's name.
    """

    uri: str
    name: str


@dataclass(frozen=True)
class Introduction(Message):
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
class Document(Message):
    """A file's identity.

    Attributes:
        uri: The file.
    """

    uri: str


@dataclass(frozen=True)
class OpenDocument(Message):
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
class Opened(Message):
    """The news that a file is open.

    Attributes:
        text_document: The file.
    """

    text_document: OpenDocument


@dataclass(frozen=True)
class SymbolSearch(Message):
    """A search for a name in the whole repo.

    Attributes:
        query: The name.
    """

    query: str


@dataclass(frozen=True)
class AtPosition(Message):
    """A question about what stands at one place.

    Attributes:
        text_document: The file.
        position: The place.
    """

    text_document: Document
    position: Position


@dataclass(frozen=True)
class ReferenceContext(Message):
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
class Below(Message):
    """A question about the classes built on one class.

    Attributes:
        item: The class, as Pyrefly sent it.
    """

    item: Node


@dataclass(frozen=True)
class Rename(Message):
    """One file's old and new names.

    Attributes:
        old_uri: Where it is.
        new_uri: Where it goes.
    """

    old_uri: str
    new_uri: str


@dataclass(frozen=True)
class Renames(Message):
    """A question about what moving files would change.

    Attributes:
        files: The moves.
    """

    files: tuple[Rename, ...]
