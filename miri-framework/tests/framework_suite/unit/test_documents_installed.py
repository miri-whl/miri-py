"""What an `api_index` says a live package has, in every shape written so far.

MIRI-PY-036's probe finds what `InstalledSurface.expected` lists, so a
shape misread here is an entry nobody checks.
"""

from __future__ import annotations

import pytest

from miri_framework.documents import ExpectedEntry, InstalledSurface
from miri_framework.json_types import JsonValue


def _expected(entry: JsonValue) -> ExpectedEntry | None:
    """What one entry, filed under `thing`, asks of the package.

    Args:
        entry: The entry as a wheel writes it.

    Returns:
        What to look for, or None when the entry was passed over.
    """
    surface = InstalledSurface.read({"api_index": {"thing": entry}})
    assert surface is not None
    return next(iter(surface.expected()), None)


@pytest.mark.unit
class TestParameters:
    """The names an entry's parameters are given under."""

    @pytest.mark.parametrize(
        ("written", "names"),
        [
            ({"params": {"a": {}, "b": {}}}, ("a", "b")),
            ({"parameters": [{"name": "a"}, {"name": ""}, {"name": 3}, "b"]}, ("a",)),
            ({"params": {}, "parameters": {"old": {}}}, ()),
            ({"params": None, "parameters": {"old": {}}}, ("old",)),
            ({"params": 3, "parameters": {"old": {}}}, ()),
            ({}, ()),
        ],
        ids=["object", "list", "params-wins", "null-is-absent", "neither", "none"],
    )
    def test_both_keys_and_both_shapes_read(
        self, written: dict[str, JsonValue], names: tuple[str, ...]
    ) -> None:
        """The schema's key wins whenever it says anything.

        Args:
            written: The entry's parameter keys.
            names: The names expected.
        """
        found = _expected({"type": "function"} | written)
        assert found == ExpectedEntry(name="thing", parameters=names)

    def test_only_a_function_answers_for_its_own(self) -> None:
        """A class's parameters belong to its methods."""
        assert _expected({"type": "class", "params": {"a": {}}}) == ExpectedEntry(
            name="thing"
        )


@pytest.mark.unit
class TestBelow:
    """The names that hang off an entry."""

    @pytest.mark.parametrize(
        ("written", "names"),
        [
            (
                {"type": "class", "key_methods": {"new": {}}, "methods": {"old": {}}},
                "new",
            ),
            ({"type": "class", "key_methods": None, "methods": {"old": {}}}, "old"),
            (
                {"type": "module", "members": {"part": {}}, "methods": {"old": {}}},
                "part",
            ),
            ({"type": "class", "methods": [{"name": "old"}]}, ""),
            ({"type": "constant", "members": {"part": {}}}, ""),
            ({"type": 3, "members": {"part": {}}}, ""),
        ],
        ids=["key-methods", "older-key", "module", "list-form", "constant", "bad-type"],
    )
    def test_the_type_says_which_key_is_read(
        self, written: dict[str, JsonValue], names: str
    ) -> None:
        """A class has methods and a module has members.

        Args:
            written: The entry.
            names: The one name expected below it, or none.
        """
        found = _expected(written)
        assert found is not None
        assert "".join(found.below) == names

    def test_a_name_with_no_object_is_still_looked_for(self) -> None:
        """Its parameters are unknown, but the index claims it exists."""
        found = _expected(
            {"type": "class", "methods": {"a": 3, "b": {"params": {"x": 1}}}}
        )
        assert found is not None
        assert found.below == {"a": (), "b": ("x",)}


@pytest.mark.unit
@pytest.mark.parametrize("entry", [3, None, [], "text"])
def test_an_entry_that_is_no_object_is_passed_over(entry: JsonValue) -> None:
    """There is nothing in it to check.

    Args:
        entry: What the index holds.
    """
    assert _expected(entry) is None
