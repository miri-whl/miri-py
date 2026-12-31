"""`sdk-manifest.json` read for one question: does the installed package have this?

MIRI-PY-036 checks every `api_index` entry against the live package, and
only a child process may import that package. The child can't use these
models, because it runs with the wheel under judgement first on `sys.path`.
So the manifest is read here, and the child gets the names it has to find
and the parameters each should take (`ExpectedEntry`), already checked.

`ApiEntry` isn't reused: it reads a list-form nesting as a map, and this
clause has always passed such a list over.
"""

from __future__ import annotations

from typing import Final

from pydantic import BaseModel, ConfigDict, Field, JsonValue, field_validator

from ..foreign import Foreign
from .manifest import FIELD_NAME, Nesting

#: The `type` of an entry that carries its own parameters, and the two
#: whose names hang off the object they describe.
ENTRY_TYPE_FUNCTION: Final[str] = "function"
ENTRY_TYPE_CLASS: Final[str] = "class"
ENTRY_TYPE_MODULE: Final[str] = "module"


class ExpectedEntry(BaseModel):
    """An `api_index` entry the installed package should have.

    Attributes:
        name: The entry's key in the index.
        parameters: The parameters it should take.
        file: The source file it says defines it; empty when it says none.
        below: The methods or members that should hang off it, each with
            the parameters it should take.
    """

    model_config = ConfigDict(frozen=True)

    name: str
    parameters: tuple[str, ...] = ()
    file: str = ""
    below: dict[str, tuple[str, ...]] = Field(default_factory=dict)


class IndexedName(Foreign):
    """The parameters an entry, a method or a member declares.

    Both spellings are read: ours wrote `parameters` for four releases and
    documents in the field carry it, while the schema has always said
    `params`.

    Attributes:
        params: The names under the schema's key; None when it is absent.
        parameters: The names under the older key; None when it is absent.
    """

    params: tuple[str, ...] | None = None
    parameters: tuple[str, ...] | None = None

    @field_validator("params", "parameters", mode="before")
    @classmethod
    def _names(cls, value: JsonValue) -> JsonValue:
        """The names a declaration carries, in either shape.

        The schema's is an object keyed by name. Our generator wrote a list
        of `{name: ...}` objects until 0.8.0. Reading one shape made every
        manifest written in the other pass without a parameter compared.

        Args:
            value: The declaration as written.

        Returns:
            The names, none for a value of neither shape, or None as it is.
        """
        if value is None:
            return None
        if isinstance(value, dict):
            return list(value)
        if not isinstance(value, list):
            return []
        return [
            name
            for item in value
            if isinstance(item, dict)
            and isinstance(name := item.get(FIELD_NAME), str)
            and name
        ]

    def declared(self) -> tuple[str, ...]:
        """The parameters it declares.

        Returns:
            The schema's `params` where given, else the older `parameters`.
        """
        return (self.parameters or ()) if self.params is None else self.params


class IndexedEntry(IndexedName):
    """One `api_index` entry.

    Attributes:
        type: What it says it is.
        file: The source file it says defines it.
        key_methods: A class's methods; None when the key is absent.
        methods: The same under the key used before 0.8.0.
        members: A module's public names.
    """

    type: str | None = None
    file: str | None = None
    key_methods: dict[str, IndexedName] | None = None
    methods: dict[str, IndexedName] | None = None
    members: dict[str, IndexedName] | None = None

    @field_validator(*Nesting, mode="before")
    @classmethod
    def _by_name(cls, value: JsonValue) -> JsonValue:
        """Read a nesting so that every name in it survives.

        A name whose own value isn't an object is still a claim that the
        name exists. Only its parameters are unknown.

        Args:
            value: The nesting as written.

        Returns:
            The map, empty for a value that isn't one, or None as it is.
        """
        if value is None:
            return None
        if not isinstance(value, dict):
            return {}
        return {
            name: item if isinstance(item, dict) else {} for name, item in value.items()
        }

    def _below(self) -> dict[str, IndexedName]:
        """The names that hang off the object this entry describes.

        Returns:
            A class's methods or a module's members; none for any other type.
        """
        if self.type == ENTRY_TYPE_MODULE:
            return self.members or {}
        if self.type != ENTRY_TYPE_CLASS:
            return {}
        return (self.methods or {}) if self.key_methods is None else self.key_methods

    def expected(self, name: str) -> ExpectedEntry:
        """What the installed package should have for this entry.

        Args:
            name: The entry's key in the index.

        Returns:
            The entry to look for. Only a function's own parameters are
            compared; a class's belong to its methods.
        """
        return ExpectedEntry(
            name=name,
            file=self.file or "",
            parameters=self.declared() if self.type == ENTRY_TYPE_FUNCTION else (),
            below={name: entry.declared() for name, entry in self._below().items()},
        )


class InstalledSurface(Foreign):
    """The part of an `sdk-manifest.json` a live package is checked against.

    Attributes:
        api_index: The entries that read, by key.
    """

    api_index: dict[str, IndexedEntry] = Field(default_factory=dict)

    def expected(self) -> tuple[ExpectedEntry, ...]:
        """Everything the index says the package has.

        Returns:
            One per entry, in the index's order.
        """
        return tuple(entry.expected(name) for name, entry in self.api_index.items())
