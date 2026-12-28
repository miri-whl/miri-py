"""JSON at the edges: frozen dataclasses out, and one typed reader in.

The tools that talk to another program (`house_rules.refactor` and
`house_rules.serena`) write their messages with `encode` and read the answers
through `Node`, so no other module handles a raw JSON value.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, fields, is_dataclass

from house_rules.constants import TEXT_ENCODING


class ToolError(Exception):
    """A step a tool can't get past, worded for the person running it."""


@dataclass(frozen=True)
class Node:
    """One value in a JSON document, read by name.

    Attributes:
        value: The parsed JSON.
    """

    value: object = None

    @property
    def is_empty(self) -> bool:
        """Whether there is nothing here: null, or a name that isn't there.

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
class NoFields:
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


def encode(message: object) -> bytes:
    """Write one message.

    Args:
        message: A dataclass.

    Returns:
        Its JSON on one line, with camelCase names.
    """
    return json.dumps(plain(message)).encode(TEXT_ENCODING)


def plain(value: object) -> object:
    """Turn a dataclass into what `json` can write.

    Args:
        value: A dataclass, a tuple of them, a `Node`, or a plain value.

    Returns:
        The same content as JSON's own types.
    """
    if isinstance(value, Node):
        return value.value
    if isinstance(value, tuple):
        return [plain(item) for item in value]
    if is_dataclass(value):
        return {
            _camel(one.name): plain(getattr(value, one.name)) for one in fields(value)
        }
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
