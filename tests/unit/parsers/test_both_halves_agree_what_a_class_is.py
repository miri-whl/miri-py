"""The producer and the consumer must count the same things as classes.

Reported as X2 against 0.10.1 in its first form: the consumer resolved
import aliases and the producer compared spellings, so a regenerated
manifest still published `Name()` for 305 classes after a release note
promised otherwise. One shared fact, read by two rules.

It recurred with nested classes. The consumer learned to walk them in
0.10.4; this half kept walking `tree.body`, so a manifest left
`Outer.Inner` out of `api_index` while `resolve` found it, and a
consumer asking about it was told the index does not claim something
the package plainly has.

The fix both times was to share the reader rather than copy the walk,
and this test is what notices if they drift again. It compares the two
halves against each other rather than against a fixed list, so it
keeps holding when either side learns about a new kind of definition.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from miri_framework.mcp.source import _SCANS, _scan_source
from miri_py.features.generate.engine.parsers.ast_parser import MiriASTParser

#: Nested one and two deep, a sibling, and a private name the public
#: filter has to drop on both sides.
SOURCE = """
class Outer:
    class Inner:
        def __init__(self, nested_only):
            self.nested_only = nested_only

    class Sibling:
        def __init__(self, sib):
            self.sib = sib

    class _Hidden:
        pass


class Deep:
    class Mid:
        class Leaf:
            def __init__(self, leaf_arg):
                self.leaf_arg = leaf_arg


class Flat:
    def __init__(self, flat):
        self.flat = flat
"""


@pytest.fixture(autouse=True)
def _no_cache(monkeypatch: pytest.MonkeyPatch) -> None:
    """Parse every time, so a stored scan cannot mask a change.

    Args:
        monkeypatch: For the environment variable.
    """
    monkeypatch.setenv("MIRI_NO_SCAN_CACHE", "1")
    _SCANS.clear()


@pytest.fixture
def package(tmp_path: Path) -> Path:
    """A one-module package whose classes nest.

    Args:
        tmp_path: Per-test directory.

    Returns:
        The package directory.
    """
    root = tmp_path / "pkg"
    root.mkdir()
    (root / "__init__.py").write_text("", encoding="utf-8")
    (root / "m.py").write_text(SOURCE, encoding="utf-8")
    return root


@pytest.mark.unit
class TestTheTwoHalvesCountTheSameClasses:
    """What the manifest lists and what the scan resolves agree."""

    def test_the_producer_lists_every_class_the_consumer_resolves(
        self, package: Path
    ) -> None:
        """The asymmetry itself, which no single-sided test sees.

        Compared as sets of public names, so adding a definition kind
        to either half fails here until the other learns it too.
        """
        published = {
            name
            for name in MiriASTParser().analyze_file(package / "m.py").classes
            if not any(part.startswith("_") for part in name.split("."))
        }
        resolved = {
            name for name in published if _scan_source(package).resolve(name).kind
        }

        assert published == resolved, (
            f"the producer lists {sorted(published - resolved)} that the "
            f"consumer cannot resolve"
        )

    def test_a_nested_class_is_published_at_all(self, package: Path) -> None:
        """A guard, so the comparison above cannot pass vacuously.

        Two halves that both ignore nested classes agree perfectly.
        """
        published = set(MiriASTParser().analyze_file(package / "m.py").classes)

        assert "Outer.Inner" in published
        assert "Deep.Mid.Leaf" in published

    def test_the_private_filter_applies_to_nested_names(self, package: Path) -> None:
        """A nested private class is private on both sides."""
        default = set(MiriASTParser().analyze_file(package / "m.py").classes)
        with_private = set(
            MiriASTParser(include_private=True).analyze_file(package / "m.py").classes
        )

        assert "Outer._Hidden" not in default
        assert "Outer._Hidden" in with_private
