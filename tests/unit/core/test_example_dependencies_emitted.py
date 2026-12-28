"""`AGENT_EXAMPLES.json` records what the PRODUCER declares, not what we infer.

`dependencies` holds the import names an example needs beyond the
package and its `Requires-Dist`. MIRI-PY-015's third clause reads it to
tell an accounted-for import from one that came out of nowhere.

This file first asserted the opposite. When the clause was implemented,
the generator was made to derive `dependencies` from each example's
imports, and that is wrong in a way worth recording: the two cases the
field exists to separate look identical to a generator. An example
importing `yaml` with `Requires-Dist: PyYAML` and an example importing
`does_not_exist_abc` are both imports that METADATA cannot explain.
Deriving the field either restates what a checker already works out, or
declares a typo as a dependency and excuses it.

It did the second. The clause became vacuous — every import was
auto-declared, so nothing could fail it — and it was caught only when a
deliberately broken example stopped failing MIRI-PY-015 while the fix
for miri-py #42 was being verified.

So the generator writes `file` and `path`, and `dependencies` is the
producer's to state.
"""

from __future__ import annotations

from typing import Final

import pytest

from miri_py.features.build.engine import (
    ExampleEntry,
    ExamplesIndex,
    build_examples_index,
)

MEMBERS: Final[list[str]] = [
    "pkg/__init__.py",
    "pkg/examples/uses_yaml.py",
    "pkg/examples/self_contained.py",
    "pkg-1.0.0.dist-info/METADATA",
]


def _entry(basename: str) -> dict:
    """One example's index entry.

    Args:
        basename: Its file name.

    Returns:
        The entry.
    """
    document = build_examples_index(MEMBERS)
    return next(e for e in document["examples"] if e["file"] == basename)


@pytest.mark.unit
class TestTheIndexRecordsOnlyWhatItKnows:
    """Where each example is, which is all a build can observe."""

    def test_every_example_is_listed(self) -> None:
        """Both examples, and nothing that is not one."""
        document = build_examples_index(MEMBERS)

        assert sorted(e["file"] for e in document["examples"]) == [
            "self_contained.py",
            "uses_yaml.py",
        ]

    def test_the_path_is_where_the_member_lives(self) -> None:
        """A consumer opens the example by this path."""
        assert _entry("uses_yaml.py")["path"] == "pkg/examples/uses_yaml.py"

    def test_the_version_is_fixed(self) -> None:
        """`agent-examples-v1` pins it at "1.0"."""
        assert build_examples_index(MEMBERS)["version"] == "1.0"


@pytest.mark.unit
class TestDependenciesAreNotInvented:
    """The reversal, asserted so it cannot come back.

    A generator that fills this field defeats the clause that reads it.
    """

    def test_no_example_gets_a_derived_dependencies_entry(self) -> None:
        """An absent field says the producer stated nothing."""
        document = build_examples_index(MEMBERS)

        assert all("dependencies" not in e for e in document["examples"])

    def test_the_builder_takes_no_source_text(self) -> None:
        """There is nothing to derive it FROM, by construction.

        Asserted at the signature, because the previous version read
        every example's source to build this field and the next person
        to add a parameter for it should have to read the docstring
        first.
        """
        import inspect

        parameters = inspect.signature(build_examples_index).parameters

        assert list(parameters) == ["wheel_members"]


@pytest.mark.unit
def test_an_entry_writes_dependencies_only_when_it_has_some() -> None:
    """An example that needs nothing puts no key in the index."""
    index = ExamplesIndex(
        examples=[
            ExampleEntry(file="a.py", path="p/examples/a.py"),
            ExampleEntry(file="b.py", path="p/examples/b.py", dependencies=("yaml",)),
        ]
    )

    assert index.as_document() == {
        "version": "1.0",
        "examples": [
            {"file": "a.py", "path": "p/examples/a.py"},
            {"file": "b.py", "path": "p/examples/b.py", "dependencies": ["yaml"]},
        ],
    }
