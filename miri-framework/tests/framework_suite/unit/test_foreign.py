"""A foreign document reads field by field: what reads is typed, what doesn't is kept.

`Foreign` is the boundary every reader of someone else's JSON goes
through (`--describe`, a changelog answer, an SBOM). These tests pin the
four things the checks rely on: a bad field reads as absent and keeps its
raw value, a bad list item is left out with its index, a nested or
self-referencing model keeps its own record, and only a value that isn't
an object fails the model.
"""

from __future__ import annotations

import pytest
from pydantic import Field, StrictBool, StrictStr

from miri_framework.foreign import Child, Foreign, as_object, children, one_or_many
from miri_framework.json_types import JsonValue
from miri_framework.operators.cli_subject import CommandSelector
from miri_framework.operators.described import Described, DescribedCommand


class Entry(Foreign):
    """A list item with one required field.

    Attributes:
        name: Required.
        on: A boolean.
    """

    name: StrictStr
    on: StrictBool | None = None


class Node(Foreign):
    """A self-referencing model.

    Attributes:
        name: The node.
        flag: A boolean.
        children: Nodes below it.
    """

    name: StrictStr
    flag: StrictBool | None = None
    children: tuple[Node, ...] = ()


class Document(Foreign):
    """A document with an alias, a list and a nested model.

    Attributes:
        schema_uri: Read from `$schema`.
        entries: The entries that read.
        nodes: A tree.
    """

    schema_uri: StrictStr | None = Field(default=None, alias="$schema")
    entries: tuple[Entry, ...] = ()
    nodes: tuple[Node, ...] = ()
    named: dict[str, Entry] = Field(default_factory=dict)
    lone: Entry | None = None


@pytest.mark.unit
class TestShapes:
    """Three questions about a value nothing has modelled."""

    @pytest.mark.parametrize("value", [None, "x", 3, True, [], [{}]])
    def test_only_an_object_is_an_object(self, value: JsonValue) -> None:
        """An empty object is one; a list of objects is not.

        Args:
            value: Something else.
        """
        assert as_object(value) is None
        assert as_object({}) == {}

    def test_one_thing_reads_as_a_list_of_it(self) -> None:
        """A list stays as it is, and null is one thing."""
        assert one_or_many("a") == ["a"]
        assert one_or_many(["a", "b"]) == ["a", "b"]
        assert one_or_many(None) == [None]

    def test_children_are_named_or_numbered(self) -> None:
        """An object gives names, a list gives indexes, a scalar nothing."""
        assert list(children({"a": 1, "b": [2]})) == [("a", 1), ("b", [2])]
        assert list(children(["x", None])) == [(0, "x"), (1, None)]
        assert list(children("text")) == []

    def test_a_child_says_where_it_sits(self) -> None:
        """A field follows a dot, an item its number, a root field nothing."""
        field, item = Child("version", "1"), Child(0, "1")
        assert field.path_under("") == "version"
        assert field.path_under("a[0]") == "a[0].version"
        assert item.path_under("a") == "a[0]"


@pytest.mark.unit
class TestFields:
    """A field of the wrong type reads as absent, and its value is kept."""

    def test_a_wrong_type_is_misread_with_its_value(self) -> None:
        """The alias is the name a message uses."""
        document = Document.model_validate({"$schema": 5})

        assert document.schema_uri is None
        assert document.misread("$schema")
        assert document.written("$schema") == 5

    def test_absent_is_not_misread(self) -> None:
        """An absent field is neither given nor misread."""
        document = Document.model_validate({})

        assert not document.misread("$schema")
        assert not document.gave("$schema")

    def test_null_is_given(self) -> None:
        """A key with null is there, which the §5.1 shape check needs."""
        assert Document.model_validate({"$schema": None}).gave("$schema")


@pytest.mark.unit
class TestLists:
    """A bad list item is left out, the rest kept with their positions."""

    RAW = {"entries": [{"name": "a"}, 7, {"on": True}, {"name": "d", "on": "yes"}]}

    def test_bad_items_are_dropped_with_their_index(self) -> None:
        """A non-object and an object missing its required field go."""
        document = Document.model_validate(self.RAW)

        assert [entry.name for entry in document.entries] == ["a", "d"]
        assert [item.index for item in document.dropped("entries")] == [1, 2]

    def test_kept_items_keep_their_written_positions(self) -> None:
        """A message about an item names the index the author wrote."""
        document = Document.model_validate(self.RAW)

        indexed = document.indexed("entries", document.entries)

        assert [(at, entry.name) for at, entry in indexed] == [(0, "a"), (3, "d")]

    def test_an_item_keeps_its_own_record(self) -> None:
        """The item read; its bad field is its own business."""
        last = Document.model_validate(self.RAW).entries[-1]

        assert last.on is None
        assert last.misread("on")

    def test_a_list_that_is_no_list_is_misread_whole(self) -> None:
        """Nothing to keep item by item."""
        document = Document.model_validate({"entries": "none"})

        assert document.entries == ()
        assert document.misread("entries")
        assert document.dropped("entries") == ()


@pytest.mark.unit
class TestNesting:
    """A self-referencing model keeps what each level left out."""

    def test_every_level_keeps_its_record(self) -> None:
        """Pydantic runs the validator twice there; success must not clear it."""
        document = Document.model_validate(
            {
                "nodes": [
                    {"name": "a", "flag": "yes", "children": [{"name": "b", "flag": 1}]}
                ]
            }
        )
        top = document.nodes[0]

        assert top.misread("flag")
        assert top.children[0].misread("flag")


@pytest.mark.unit
class TestMaps:
    """A map field drops each entry that doesn't read, under its key."""

    def test_bad_entries_are_dropped_with_their_key(self) -> None:
        """The entries that read stay; the others are kept by key."""
        document = Document.model_validate(
            {"named": {"a": {"name": "a"}, "b": 3, "c": {"on": True}}}
        )

        assert set(document.named) == {"a"}
        assert document.dropped_keys("named") == ("b", "c")
        assert [item.value for item in document.dropped("named")] == [3, {"on": True}]
        assert not document.misread("named")

    def test_a_map_that_is_no_map_is_misread_whole(self) -> None:
        """A list where a map belongs is the field's whole value."""
        document = Document.model_validate({"named": ["a"]})

        assert document.named == {}
        assert document.misread("named")
        assert document.dropped_keys("named") == ()

    def test_a_nested_model_is_not_read_as_a_map(self) -> None:
        """A nested model's missing field also puts a string in the error.

        Only a field declared as a map drops by key; here the nested
        object fails whole.
        """
        document = Document.model_validate({"lone": {"on": True}})

        assert document.lone is None
        assert document.misread("lone")
        assert document.dropped_keys("lone") == ()


@pytest.mark.unit
class TestParse:
    """Only text that isn't one JSON object gives no model."""

    @pytest.mark.parametrize("text", ["not json", "[1, 2]", '"text"'])
    def test_no_object_no_model(self, text: str) -> None:
        """The reader reports it; nothing raises."""
        assert Document.parse(text) is None

    def test_an_object_always_reads(self) -> None:
        """Every field optional: any object is a document."""
        document = Document.parse('{"unknown": 1}')

        assert document is not None
        assert document.unread() == ()
        assert document.written("unknown") == 1


@pytest.mark.unit
class TestMarks:
    """Choosing a command reads a mark's intent; running one bare doesn't."""

    def command(self, **marks: object) -> DescribedCommand:
        """A command entry with the given marks, as a subject wrote them.

        Args:
            marks: The marks.

        Returns:
            The command.
        """
        document = Described.model_validate({"commands": [{"name": "x", **marks}]})
        return document.commands[0]

    def test_yes_selects_but_is_not_a_declaration(self) -> None:
        """A rule that wants a mutating command takes "yes"; safety doesn't."""
        command = self.command(
            mutating="no", destructive=False, open_world=False, uses_model=False
        )

        assert CommandSelector(mutating=False).admits(command)
        assert not command.declared_safe()

    def test_a_flag_with_an_unreadable_mark_is_not_left_alone(self) -> None:
        """A mark that might mean true keeps the flag out of a bare run."""
        document = Described.model_validate(
            {"commands": [{"name": "x", "flags": [{"name": "--f", "mutating": "y"}]}]}
        )

        assert not document.commands[0].flags[0].leaves_alone()
