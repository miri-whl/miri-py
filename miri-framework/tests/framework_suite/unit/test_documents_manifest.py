"""`sdk-manifest.json` reads once, and a bad entry still counts as a name.

The score engine's checks read the manifest through `ShippedManifest`.
These tests pin what they rely on: an index that isn't an object reads
as no index, an entry that isn't an object is left out but keeps its key,
the three nestings are walked (each also written as a list of named
objects), and a field of the wrong type is absent while its raw value
stays at hand for a message.
"""

from __future__ import annotations

from typing import Final

import pytest

from miri_framework.documents import ApiEntry, Nesting, ShippedManifest

CLIENT: Final[dict] = {
    "purpose": "Talks to the service.",
    "file": "client.py",
    "key_methods": {"greet": {"purpose": "Greet."}},
    "methods": [{"name": "close"}, {"purpose": "No name."}, 3],
}
MODULE: Final[dict] = {
    "members": {"Thing": {"key_methods": {"run": {}}}, "broken": "text"},
}


def _manifest(document: dict) -> ShippedManifest:
    """Read a document that must read.

    Args:
        document: The manifest as a wheel writes it.

    Returns:
        The manifest.
    """
    manifest = ShippedManifest.read(document)
    assert manifest is not None
    return manifest


@pytest.mark.unit
class TestTheIndex:
    """What counts as an index, and which keys it gives."""

    def test_nothing_is_no_manifest(self) -> None:
        """An absent document reads as no manifest, which the context relies on."""
        assert ShippedManifest.read(None) is None

    def test_an_absent_index_is_no_index(self) -> None:
        """No `api_index` key."""
        assert not _manifest({}).has_index()

    def test_an_index_written_as_a_list_is_no_index(self) -> None:
        """A list is the wrong type for the whole field."""
        manifest = _manifest({"api_index": ["Client"]})

        assert not manifest.has_index()
        assert manifest.index_names() == []

    def test_an_empty_index_is_an_index(self) -> None:
        """Present and an object, with nothing in it."""
        assert _manifest({"api_index": {}}).has_index()

    def test_an_entry_that_is_not_an_object_keeps_its_key(self) -> None:
        """`"Legacy": 3` still claims a `Legacy`."""
        manifest = _manifest({"api_index": {"Client": CLIENT, "Legacy": 3}})

        assert manifest.index_names() == ["Client", "Legacy"]
        assert dict(manifest.entries())["Legacy"] is None


@pytest.mark.unit
class TestNestedNames:
    """The walks the checks take through the nestings."""

    def test_every_nesting_is_qualified(self) -> None:
        """`key_methods`, `methods` (as a list) and `members`, at every depth."""
        manifest = _manifest({"api_index": {"Client": CLIENT, "pkg.mod": MODULE}})

        assert manifest.qualified_names() == {
            "Client",
            "Client.greet",
            "Client.close",
            "pkg.mod",
            "pkg.mod.Thing",
            "pkg.mod.Thing.run",
            "pkg.mod.broken",
        }

    def test_addressing_leaves_out_the_legacy_key(self) -> None:
        """§5.4 walks `members` and `key_methods` only."""
        manifest = _manifest({"api_index": {"Client": CLIENT}})

        assert manifest.addressable_names() == {"Client", "Client.greet"}

    def test_a_list_item_without_a_name_is_passed_over(self) -> None:
        """Nothing to file it under, so it is neither a name nor dropped."""
        entry = ApiEntry.read(CLIENT)
        assert entry is not None

        assert [name for name, _ in entry.children(Nesting.METHODS)] == ["close"]

    def test_a_listed_item_is_walked_into(self) -> None:
        """A named list item is an entry and nests like one."""
        entry = ApiEntry.read(
            {"members": [{"name": "Thing", "key_methods": {"run": {}}}]}
        )
        assert entry is not None

        assert entry.names_below("mod", (Nesting.MEMBERS, Nesting.KEY_METHODS)) == {
            "mod.Thing",
            "mod.Thing.run",
        }


@pytest.mark.unit
class TestFields:
    """Each field reads typed, and a wrong one keeps its raw value."""

    def test_an_entry_keeps_its_object_as_written(self) -> None:
        """The shape comparison reads the entry exactly as shipped."""
        manifest = _manifest({"api_index": {"Client": CLIENT}})

        assert manifest.api_index["Client"].as_written() == CLIENT
        assert manifest.api_index["Client"].file == "client.py"

    def test_a_format_of_the_wrong_type_is_kept_for_the_message(self) -> None:
        """MIRI-PY-045 names the value it rejects."""
        manifest = _manifest({"code_index": {"path": "x.scip", "format": 7}})
        pointer = manifest.code_index
        assert pointer is not None

        assert pointer.format is None
        assert pointer.written("format") == 7

    def test_quick_reference_keeps_only_names(self) -> None:
        """A list item that isn't a string is left out."""
        manifest = _manifest({"quick_reference": {"primary_classes": ["Client", 3]}})
        reference = manifest.quick_reference
        assert reference is not None

        assert reference.primary_classes == ("Client",)

    def test_a_declared_surface_reads(self) -> None:
        """`surface_coverage` and its exclude patterns."""
        manifest = _manifest(
            {"surface_coverage": "declared", "surface_scope": {"exclude": ["api/*"]}}
        )
        scope = manifest.surface_scope
        assert scope is not None

        assert manifest.surface_coverage == "declared"
        assert scope.exclude == ("api/*",)
        assert manifest.declares_a_subset()
        assert manifest.excluded_patterns() == ("api/*",)

    @pytest.mark.parametrize("coverage", [None, "complete"])
    def test_a_complete_surface_excludes_nothing(self, coverage: str | None) -> None:
        """A scope counts only beside `declared`; absent means complete.

        Args:
            coverage: The `surface_coverage` as written.
        """
        manifest = _manifest(
            {"surface_coverage": coverage, "surface_scope": {"exclude": ["api/*"]}}
        )

        assert not manifest.declares_a_subset()
        assert manifest.excluded_patterns() == ()

    def test_a_declared_surface_with_no_scope_excludes_nothing(self) -> None:
        """The producer chose a subset and named nothing it leaves out."""
        assert _manifest({"surface_coverage": "declared"}).excluded_patterns() == ()

    def test_the_first_names_are_classes_then_methods(self) -> None:
        """No `quick_reference` reads as one that names nothing."""
        manifest = _manifest(
            {"quick_reference": {"key_methods": ["go"], "primary_classes": ["Client"]}}
        )

        assert manifest.first_names().headline_symbols() == ("Client", "go")
        assert _manifest({}).first_names().headline_symbols() == ()
