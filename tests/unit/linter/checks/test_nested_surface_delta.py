"""A method removed from a class is a removed public interface.

`api_index` nests what a consumer can call: a class holds its methods
under `key_methods`, and since 0.8.0 a module entry holds its public
names under `members`. Reading only the top level means a release can
delete `Client.from_env` and have both previous-release checks report
`condition_not_applicable`, which states that the release changed
nothing.

The name walk (now `ShippedManifest.qualified_names`) existed to
prevent exactly that, and it read the key `methods`. When the generator moved to the schema's own
`key_methods`, every method vanished from the surface at once and the
only symptom was a removal going unreported. Nothing failed, no test
covered it, and it was found by re-running the scenario in
`docs/guides/gate-your-release.md` and noticing the guide's claim had
stopped being true.

So the name walk reads all three nestings, and the shape comparison
behind MIRI-PY-043 walks them too: a class that loses a method changes
what a consumer can call while every top-level field stays where it
was.
"""

from __future__ import annotations

from typing import Final

import pytest

from miri_framework.documents import ShippedManifest
from miri_framework.json_types import JsonObject
from miri_py.features.score.engine.implementations.freshness import _measured_delta

CLASS_ENTRY: Final[dict] = {
    "type": "class",
    "purpose": "Talks to the service.",
    "key_methods": {
        "greet": {"purpose": "Greet.", "params": {}, "returns": "str"},
        "from_env": {"purpose": "From env.", "params": {}, "returns": "Client"},
    },
}


def _without_from_env() -> dict:
    """The same class entry with one method gone.

    Returns:
        The entry, carrying only `greet`.
    """
    entry = {**CLASS_ENTRY, "key_methods": dict(CLASS_ENTRY["key_methods"])}
    del entry["key_methods"]["from_env"]
    return entry


def _qualified_names(api_index: dict) -> set[str]:
    """Every qualified name a manifest carrying this index gives.

    Args:
        api_index: The index as a wheel would write it.

    Returns:
        The names.
    """
    manifest = ShippedManifest.read({"api_index": api_index})
    assert manifest is not None
    return manifest.qualified_names()


@pytest.mark.unit
class TestEveryNestingIsWalked:
    """Three spellings are live, and reading one is not reading three."""

    def test_key_methods_are_named(self) -> None:
        """The schema's spelling, and what the generator writes now."""
        assert "Client.from_env" in _qualified_names({"Client": CLASS_ENTRY})

    def test_the_legacy_spelling_still_counts(self) -> None:
        """`methods` ships in wheels released before 0.8.0.

        Dropping it would make every one of those releases read as
        having no methods, which is the same silence from the other
        direction.
        """
        index = {"Legacy": {"type": "class", "methods": {"old": {}}}}

        assert "Legacy.old" in _qualified_names(index)

    def test_module_members_are_named(self) -> None:
        """0.8.0's module entry, and it nests further.

        A `members` value is an api_component in its own right, so a
        class inside a module carries its own methods.
        """
        index = {
            "pkg.mod": {
                "type": "module",
                "members": {"Thing": {"type": "class", "key_methods": {"run": {}}}},
            }
        }

        names = _qualified_names(index)

        assert {"pkg.mod", "pkg.mod.Thing", "pkg.mod.Thing.run"} <= names


@pytest.mark.unit
class TestARemovedMethodIsADelta:
    """MIRI-PY-043 measures the shape, so the shape has to include it."""

    def test_losing_a_method_changes_the_entry(self) -> None:
        """The regression. This measured as an empty delta."""
        delta = _measured_delta(
            {"Client": _without_from_env()}, {"Client": CLASS_ENTRY}
        )

        assert delta == [("Client", "changed the shape of")]

    def test_a_changed_method_signature_counts(self) -> None:
        """`params` is signature-bearing wherever it appears."""
        changed = {**CLASS_ENTRY, "key_methods": dict(CLASS_ENTRY["key_methods"])}
        changed["key_methods"]["greet"] = {
            "purpose": "Greet.",
            "params": {"loudly": {"type": "bool", "required": False}},
            "returns": "str",
        }

        assert _measured_delta({"Client": changed}, {"Client": CLASS_ENTRY})

    def test_reworded_prose_is_not_a_change(self) -> None:
        """The control, and the reason `purpose` is left out.

        A MUST that fires on an edited docstring earns a reputation for
        noise, and the next release is shipped with the check disabled.
        """
        reworded = {**CLASS_ENTRY, "key_methods": dict(CLASS_ENTRY["key_methods"])}
        reworded["key_methods"]["greet"] = {
            "purpose": "Return a greeting for this client.",
            "params": {},
            "returns": "str",
        }

        assert _measured_delta({"Client": reworded}, {"Client": CLASS_ENTRY}) == []


@pytest.mark.unit
class TestAMalformedNesting:
    """Two releases whose entries carry a nesting of the wrong shape."""

    @pytest.mark.parametrize(
        ("current", "previous", "changed"),
        [
            # A nesting that isn't a map is not part of the shape.
            ({"key_methods": [{"name": "a"}]}, {"key_methods": 3}, False),
            ({"key_methods": None}, {}, False),
            # An empty map is, and so is a child that isn't an object.
            ({"key_methods": {}}, {}, True),
            ({"key_methods": {"a": 1}}, {"key_methods": {"a": 2}}, True),
            ({"key_methods": {"a": None}}, {"key_methods": {"a": {}}}, True),
            ({"members": {"a": [1]}}, {"members": {"a": [1]}}, False),
            # A null field is given; an absent one is not.
            ({"returns": None}, {}, True),
            ({"members": {"a": {"params": None}}}, {"members": {"a": {}}}, True),
            # `params` carries a signature below the top level only.
            ({"params": 1}, {"params": 2}, False),
        ],
    )
    def test_only_what_can_be_compared_is(
        self, current: JsonObject, previous: JsonObject, changed: bool
    ) -> None:
        """Junk compares as written, and equal junk is no change.

        Args:
            current: This release's entry.
            previous: The prior release's entry.
            changed: Whether that is a changed shape.
        """
        delta = _measured_delta({"Client": current}, {"Client": previous})

        assert delta == ([("Client", "changed the shape of")] if changed else [])
