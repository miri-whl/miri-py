"""Models for documents someone else wrote: read what reads, keep what didn't.

A `--describe`, a changelog answer or an SBOM comes from the program under
judgement, so a field of the wrong type is a finding for a check to
report, not an error to raise. A strict model of the whole document would
lose the verdict on every good field because of one bad one, and a model
typed `JsonValue` throughout leaves every reader to test each value's type
again. A `Foreign` model does neither. Each field has its real type. A
field whose value doesn't read is left at its default. A list item that
doesn't read is left out of its list. Each is kept as an `Unread`, and the
raw value stays available for a message (`written`).

Only a value that isn't an object, or one missing a required field, fails
the model itself, and then the model one level up keeps it as an `Unread`
in turn.

A field the model declares as a map (`dict[str, Entry]`) is read entry by
entry the same way: an entry that doesn't read is left out of the map and
kept as an `Unread` under its key.
"""

from __future__ import annotations

import json
import types
from collections.abc import Collection, Iterator, Mapping, Sequence
from dataclasses import dataclass
from dataclasses import field as dataclass_field
from typing import (
    Final,
    Literal,
    NamedTuple,
    Self,
    TypeVar,
    Union,
    get_args,
    get_origin,
)

from pydantic import (
    BaseModel,
    ConfigDict,
    JsonValue,
    ModelWrapValidatorHandler,
    PrivateAttr,
    ValidationError,
    model_validator,
)
from pydantic.fields import FieldInfo
from pydantic_core import ErrorDetails

from .json_types import JsonObject

#: How deep a field's own error location starts: the field's name.
FIELD_AT: Final[int] = 0
#: Where a list item's index, or a map entry's key, sits in an error location.
INDEX_AT: Final[int] = 1
#: The keys of a pydantic error this module reads.
ERROR_LOCATION: Final[Literal["loc"]] = "loc"
ERROR_MESSAGE: Final[Literal["msg"]] = "msg"
ERROR_TYPE: Final = "type"
ERROR_INPUT: Final = "input"

Item = TypeVar("Item")


def as_object(value: JsonValue) -> JsonObject | None:
    """A value as an object, when it is one.

    Args:
        value: The value as written.

    Returns:
        The object, empty ones included; None for anything else.
    """
    return value if isinstance(value, dict) else None


def one_or_many(value: JsonValue) -> list[JsonValue]:
    """A field that holds either one thing or a list of them, as a list.

    Args:
        value: The value as written.

    Returns:
        The list's items, or the value alone.
    """
    return value if isinstance(value, list) else [value]


class Child(NamedTuple):
    """One value directly inside an object or a list.

    Attributes:
        at: The field's name, or the item's index.
        value: What is there.
    """

    at: str | int
    value: JsonValue

    def path_under(self, parent: str) -> str:
        """Where this value sits in its document.

        Args:
            parent: Where its holder sits; empty at the root.

        Returns:
            The path, such as `a.b` for a field and `a[0]` for an item.
        """
        if isinstance(self.at, int):
            return f"{parent}[{self.at}]"
        return f"{parent}.{self.at}" if parent else self.at


def children(value: JsonValue) -> Iterator[Child]:
    """What a value holds directly, with the name or index it is under.

    For a reader that looks through a document at any depth, because its
    shape is too free to model.

    Args:
        value: The value as written.

    Yields:
        Each field of an object by its name, or each item of a list by its
        index, in the document's order; nothing for a value that holds none.
    """
    if isinstance(value, dict):
        yield from (Child(name, held) for name, held in value.items())
    elif isinstance(value, list):
        yield from (Child(index, held) for index, held in enumerate(value))


@dataclass(frozen=True)
class Unread:
    """A value the document gave that didn't read as its field's type.

    Attributes:
        field: The field, by its name in the document.
        value: The value as written.
        reason: What pydantic found wrong with it.
        index: The item's position when the value is one item of a list;
            None otherwise.
        key: The entry's key when the value is one entry of a map; None
            otherwise. With neither, the value is the field's whole value.
    """

    field: str
    value: JsonValue
    reason: str
    index: int | None = None
    key: str | None = None

    def is_whole(self) -> bool:
        """Whether this is the field's whole value, not one item or entry.

        Returns:
            True when neither an index nor a key places it.
        """
        return self.index is None and self.key is None


class Foreign(BaseModel):
    """A model of a document someone else wrote, read field by field.

    Subclasses declare real types (`StrictStr`, `StrictBool`, an enum, a
    nested `Foreign`, a tuple of them) and add the methods that judge
    them. A subclass keeps `extra="ignore"`: fields nobody reads stay
    out of the model, and `written` still has them.
    """

    model_config = ConfigDict(frozen=True, extra="ignore", populate_by_name=True)

    _unread: tuple[Unread, ...] = PrivateAttr(default=())
    _written: JsonObject = PrivateAttr(default_factory=dict)

    @model_validator(mode="wrap")
    @classmethod
    def _read_what_reads(
        cls, data: JsonValue, handler: ModelWrapValidatorHandler[Self]
    ) -> Self:
        """Validate, leaving out each field and list item that doesn't read.

        Args:
            data: The value as written.
            handler: Pydantic's own validation.

        Returns:
            The model, with what it left out kept.

        Raises:
            ValidationError: When the value isn't an object, or a required
                field doesn't read.
        """
        written = data if isinstance(data, dict) else None
        if written is None:
            return handler(data)
        try:
            model = handler(written)
        except ValidationError as error:
            kept, unread = _without_unread(cls, written, error.errors())
            model = handler(kept)
            model._unread = tuple(unread)
        # A self-referencing model runs this validator twice, the inner call
        # inside the outer one's handler, so success keeps what the inner
        # call left out rather than clearing it.
        model._written = written
        return model

    @classmethod
    def parse(cls, text: str) -> Self | None:
        """Read a JSON document.

        Args:
            text: What the program printed, or a file's contents.

        Returns:
            The model; None when the text isn't one JSON object, or a
            required field doesn't read.
        """
        try:
            return cls.model_validate(json.loads(text))
        except (ValueError, ValidationError):
            return None

    @classmethod
    def read(cls, value: JsonValue) -> Self | None:
        """Read a value already parsed.

        Args:
            value: The value as written.

        Returns:
            The model; None when the value isn't an object, or a required
            field doesn't read.
        """
        try:
            return cls.model_validate(value)
        except ValidationError:
            return None

    def unread(self, field: str | None = None) -> tuple[Unread, ...]:
        """What the document gave that didn't read.

        Args:
            field: One field, by its name in the document; every field
                when None.

        Returns:
            The values left out, in the document's order.
        """
        return tuple(
            item for item in self._unread if field is None or item.field == field
        )

    def misread(self, field: str) -> bool:
        """Whether the field's whole value was given and didn't read.

        Args:
            field: The field, by its name in the document.

        Returns:
            True when the value is there but of the wrong type; False when
            it read, or is absent, or only some of its items didn't read.
        """
        return any(item.is_whole() for item in self.unread(field))

    def dropped(self, field: str) -> tuple[Unread, ...]:
        """The items of a list, or entries of a map, left out for not reading.

        Args:
            field: The field, by its name in the document.

        Returns:
            Each one left out, with its index or key, in the document's
            order.
        """
        return tuple(item for item in self.unread(field) if not item.is_whole())

    def dropped_keys(self, field: str) -> tuple[str, ...]:
        """The keys of a map field whose entries didn't read.

        Args:
            field: The field, by its name in the document.

        Returns:
            Each key left out, in the document's order.
        """
        return tuple(item.key for item in self.dropped(field) if item.key is not None)

    def indexed(self, field: str, items: Sequence[Item]) -> list[tuple[int, Item]]:
        """Each item of a list field that read, with its index as written.

        Args:
            field: The field, by its name in the document.
            items: The field's value: the items that read.

        Returns:
            Each item with its position in the list as the document wrote
            it, counting the items left out.
        """
        left_out = {item.index for item in self.dropped(field)}
        positions = (
            at for at in range(len(items) + len(left_out)) if at not in left_out
        )
        return list(zip(positions, items, strict=False))

    def gave(self, field: str) -> bool:
        """Whether the document gives the field at all, read or not.

        Args:
            field: The field, by its name in the document.

        Returns:
            True when the key is there, null included.
        """
        return field in self._written

    def written(self, field: str) -> JsonValue:
        """A field's value exactly as the document wrote it, for a message.

        Args:
            field: The field, by its name in the document.

        Returns:
            The value; None when the field is absent.
        """
        return self._written.get(field)

    def as_written(self) -> JsonObject:
        """The whole object as written, for a reader that walks it by path.

        Returns:
            The object.
        """
        return self._written


@dataclass(frozen=True)
class _Failures:
    """Why values didn't read, by how much of the field each one is.

    Attributes:
        whole: Field to the reason its whole value failed.
        items: List field to each failing item's index and reason.
        entries: Map field to each failing entry's key and reason.
    """

    whole: dict[str, str] = dataclass_field(default_factory=dict)
    items: dict[str, dict[int, str]] = dataclass_field(default_factory=dict)
    entries: dict[str, dict[str, str]] = dataclass_field(default_factory=dict)


def _failures(
    errors: list[ErrorDetails],
    keys: Mapping[str, str],
    *,
    lists: Collection[str],
    maps: Collection[str],
) -> _Failures:
    """Pydantic's errors, sorted by the value each one is about.

    The first reason for a value stands. Once a field's whole value has
    failed, its items and entries no longer count.

    Args:
        errors: The errors for one object.
        keys: Each field's name in the document, by its name in the model.
        lists: The fields the document gives as a list.
        maps: The map fields the document gives as an object.

    Returns:
        The failures.
    """
    found = _Failures()
    for error in errors:
        location = error[ERROR_LOCATION]
        reason = error[ERROR_MESSAGE]
        key = keys.get(str(location[FIELD_AT]), str(location[FIELD_AT]))
        place = location[INDEX_AT] if len(location) > INDEX_AT else None
        if key in found.whole:
            continue
        if key in lists and type(place) is int:
            found.items.setdefault(key, {}).setdefault(place, reason)
        elif key in maps and type(place) is str:
            found.entries.setdefault(key, {}).setdefault(place, reason)
        else:
            found.whole[key] = reason
            found.items.pop(key, None)
            found.entries.pop(key, None)
    return found


def _without_items(
    field: str, items: list[JsonValue], failed: Mapping[int, str]
) -> tuple[list[JsonValue], list[Unread]]:
    """A list without the items that failed, and those items.

    Args:
        field: The field, by its name in the document.
        items: The list as written.
        failed: Each failing item's index and reason.

    Returns:
        The items to keep, and the ones taken out in the list's order.
    """
    kept = [item for at, item in enumerate(items) if at not in failed]
    return kept, [
        Unread(field, items[at], failed[at], index=at) for at in sorted(failed)
    ]


def _without_entries(
    field: str, entries: JsonObject, failed: Mapping[str, str]
) -> tuple[JsonObject, list[Unread]]:
    """A map without the entries that failed, and those entries.

    Args:
        field: The field, by its name in the document.
        entries: The map as written.
        failed: Each failing entry's key and reason.

    Returns:
        The entries to keep, and the ones taken out.
    """
    kept = {name: entry for name, entry in entries.items() if name not in failed}
    return kept, [
        Unread(field, entries[name], reason, key=name)
        for name, reason in failed.items()
    ]


def _without_unread(
    model: type[Foreign], written: JsonObject, errors: list[ErrorDetails]
) -> tuple[JsonObject, list[Unread]]:
    """The object with each value that failed taken out, and those values.

    A list's failing items are taken out of the list one by one, and a map
    field's failing entries out of the map by key; a field whose whole value
    failed is taken out of the object. A required field taken out fails the
    next validation, as it should.

    Args:
        model: The model being read.
        written: The object as written.
        errors: Pydantic's errors for it.

    Returns:
        The object to validate again, and what was taken out.
    """
    maps = _map_fields(model)
    lists = {key: value for key, value in written.items() if isinstance(value, list)}
    objects = {
        key: value
        for key, value in written.items()
        if key in maps and isinstance(value, dict)
    }
    failures = _failures(
        errors, _document_keys(model), lists=lists.keys(), maps=objects.keys()
    )
    kept = {key: value for key, value in written.items() if key not in failures.whole}
    unread = [
        Unread(key, written.get(key), reason) for key, reason in failures.whole.items()
    ]
    for key, failed_items in failures.items.items():
        kept[key], left_out = _without_items(key, lists[key], failed_items)
        unread.extend(left_out)
    for key, failed_entries in failures.entries.items():
        kept[key], left_out = _without_entries(key, objects[key], failed_entries)
        unread.extend(left_out)
    return kept, unread


def _document_keys(model: type[Foreign]) -> dict[str, str]:
    """Each field's name in the document, by its name in the model.

    Args:
        model: The model.

    Returns:
        The alias where a field has one, else its own name.
    """
    return {name: field.alias or name for name, field in model.model_fields.items()}


def _map_fields(model: type[Foreign]) -> frozenset[str]:
    """The fields the model declares as maps, by their names in the document.

    Only these drop a failing entry by key. A nested model's missing field
    also puts a string at the same place in an error's location, so the
    declaration, not the error, says which it is.

    Args:
        model: The model.

    Returns:
        Each map field's document name.
    """
    return frozenset(
        field.alias or name
        for name, field in model.model_fields.items()
        if _is_map(field)
    )


def _is_map(field: FieldInfo) -> bool:
    """Whether a field is declared as a map, optional or not.

    Args:
        field: The field.

    Returns:
        True for `dict[...]`, `Mapping[...]` or either in a union.
    """
    annotation = field.annotation
    origin = get_origin(annotation)
    # `Optional[X]` has the origin `Union`; `X | None`, `types.UnionType`.
    union = origin is Union or origin is types.UnionType
    members = get_args(annotation) if union else (annotation,)
    return any(
        get_origin(member) is dict or get_origin(member) is Mapping
        for member in members
    )
