"""`AGENT_EXAMPLES.json` must say what its examples need.

MIRI-PY-015's third clause reads a `dependencies` entry holding IMPORT
names. Before 0.8.0 the field had no schema, no producer emitted it and
no linter read it, so the clause could not be implemented — the gap
behind miri-py #25. Our generator wrote `file` and `path` and nothing
else.

The field is what a producer states so that no linter has to guess at
the mapping from `PyYAML` to `yaml`. These tests hold the generator to
stating it, and to leaving it out where there is nothing to state: an
empty array on every entry would put a key on every example in order to
say nothing.
"""

from __future__ import annotations

from typing import Final

import pytest

from miri_py.core.wheel_enhancer import build_examples_index

MEMBERS: Final[list[str]] = [
    "pkg/__init__.py",
    "pkg/examples/uses_yaml.py",
    "pkg/examples/self_contained.py",
    "pkg-1.0.0.dist-info/METADATA",
]

SOURCES: Final[dict[str, str]] = {
    "pkg/examples/uses_yaml.py": (
        '"""Reads a config."""\nimport os\n\nimport yaml\nimport requests.adapters\n\n'
        "print(yaml, os, requests)\n"
    ),
    "pkg/examples/self_contained.py": (
        '"""Uses the package."""\nimport json\n\nimport pkg\nfrom . import helpers\n\n'
        "print(json, pkg, helpers)\n"
    ),
}


def _entry(basename: str) -> dict:
    """One example's index entry.

    Args:
        basename: Its file name.

    Returns:
        The entry.
    """
    document = build_examples_index(MEMBERS, SOURCES)
    return next(e for e in document["examples"] if e["file"] == basename)


@pytest.mark.unit
class TestDependenciesAreDeclared:
    """What the example imports from outside the package."""

    def test_a_third_party_import_is_named(self) -> None:
        """`yaml`, the import name — never `PyYAML>=6`.

        A requirement string would reproduce the mapping problem
        inside the artifact, where the check would have to solve it
        again.
        """
        assert "yaml" in _entry("uses_yaml.py")["dependencies"]

    def test_a_dotted_import_is_named_by_its_root(self) -> None:
        """`import requests.adapters` needs `requests` installed."""
        assert "requests" in _entry("uses_yaml.py")["dependencies"]

    def test_the_order_is_stable(self) -> None:
        """Sorted, so regenerating diffs cleanly.

        `rglob` ordering already reshuffled a manifest once, which
        showed as a diff of moves nobody made.
        """
        assert _entry("uses_yaml.py")["dependencies"] == ["requests", "yaml"]


@pytest.mark.unit
class TestNothingToDeclareStaysSilent:
    """The control, and what the schema reads the same way."""

    def test_stdlib_and_the_package_are_not_dependencies(self) -> None:
        """`json`, `pkg` and a relative import account for themselves."""
        assert "dependencies" not in _entry("self_contained.py")

    def test_an_index_built_without_sources_declares_nothing(self) -> None:
        """The pre-0.8.0 document, and still valid.

        The field is optional, so an index built where the sources
        could not be read says nothing rather than guessing.
        """
        document = build_examples_index(MEMBERS)

        assert all("dependencies" not in e for e in document["examples"])
