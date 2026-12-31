"""JSON at the edges: frozen dataclasses out, and one typed reader in.

A message to another program is a `Message`, which writes itself. Everything
read, from ast-grep's matches to a repo's settings, comes in through `Node`, so
no other module handles a raw JSON value.
"""

from __future__ import annotations

import json
from collections.abc import Mapping
from dataclasses import dataclass, fields
from typing import TypeAlias

from house_rules.constants import TEXT_ENCODING

#: A JSON value, as the `json` and `tomllib` modules return it.
JsonValue: TypeAlias = (
    "str | int | float | bool | None | list[JsonValue] | dict[str, JsonValue]"
)
#: A JSON object.
JsonObject: TypeAlias = dict[str, JsonValue]


class ToolError(Exception):
    """A step a tool can't get past, worded for the person running it."""


@dataclass(frozen=True)
class Node:
    """One value in a JSON document, read by name.

    Attributes:
        value: The parsed JSON.
    """

    value: JsonValue = None

    @property
    def is_empty(self) -> bool:
        """Whether there is nothing here: null, or a name that isn't there.

        Returns:
            True when the value is None.
        """
        return self.value is None

    @property
    def is_object(self) -> bool:
        """Whether it holds named fields.

        Returns:
            True for an object, an empty one included.
        """
        return isinstance(self.value, dict)

    @property
    def is_list(self) -> bool:
        """Whether it holds items.

        Returns:
            True for a list, an empty one included.
        """
        return isinstance(self.value, list)

    @property
    def is_text(self) -> bool:
        """Whether it is a string.

        Returns:
            True for a string, an empty one included.
        """
        return isinstance(self.value, str)

    @property
    def is_count(self) -> bool:
        """Whether it is a whole number of zero or more.

        Returns:
            True for an int that isn't a bool and isn't negative.
        """
        return (
            isinstance(self.value, int)
            and not isinstance(self.value, bool)
            and self.value >= 0
        )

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

    def named(self) -> dict[str, Node]:
        """The fields of an object.

        Returns:
            Each value by its name, none when the value isn't an object.
        """
        if not isinstance(self.value, dict):
            return {}
        return {str(name): Node(item) for name, item in self.value.items()}

    def text(self, default: str | None = None) -> str:
        """The value as a string.

        Args:
            default: What to answer for anything else; None to refuse it.

        Returns:
            The string.

        Raises:
            ToolError: The value is something else, and there is no default.
        """
        if isinstance(self.value, str):
            return self.value
        if default is None:
            raise ToolError(f"found {self.value!r} where text belongs")
        return default

    def number(self) -> int:
        """The value as a whole number.

        Returns:
            The number.

        Raises:
            ToolError: The value is something else.
        """
        if not isinstance(self.value, int):
            raise ToolError(f"found {self.value!r} where a number belongs")
        return self.value


@dataclass(frozen=True)
class Message:
    """What we send another program. Each kind of message is a subclass."""

    def body(self) -> JsonObject:
        """The message as JSON's own types.

        Returns:
            Its fields, with camelCase names.
        """
        held = ((one.name, getattr(self, one.name)) for one in fields(self))
        return {_camel(name): plain(value) for name, value in held}

    def encode(self) -> bytes:
        """The message as it is sent.

        Returns:
            Its JSON on one line.
        """
        return json.dumps(self.body()).encode(TEXT_ENCODING)


#: What a message's field may hold.
Plain: TypeAlias = (
    "JsonValue | Node | Message | tuple[Plain, ...] | list[Plain] | Mapping[str, Plain]"
)


@dataclass(frozen=True)
class NoFields(Message):
    """An empty object."""


def decode(body: bytes | str) -> Node:
    """Read one document.

    Args:
        body: Its JSON.

    Returns:
        The document.

    Raises:
        ToolError: It isn't JSON.
    """
    try:
        return Node(json.loads(body))
    except ValueError as error:
        raise ToolError(f"JSON that doesn't read: {error}") from error


def plain(value: Plain) -> JsonValue:
    """Turn a message, or what one holds, into what `json` can write.

    Args:
        value: A message, a `Node`, a plain value, or several of them.

    Returns:
        The same content as JSON's own types.
    """
    if isinstance(value, Node):
        return value.value
    if isinstance(value, Message):
        return value.body()
    if isinstance(value, list | tuple):
        return [plain(item) for item in value]
    if isinstance(value, Mapping):
        return {name: plain(item) for name, item in value.items()}
    return value


def _camel(name: str) -> str:
    """A field's name as JSON protocols spell it.

    Args:
        name: The Python name, such as `text_document`.

    Returns:
        The protocol's name, such as `textDocument`.
    """
    first, *rest = name.split("_")
    return first + "".join(part.capitalize() for part in rest)
