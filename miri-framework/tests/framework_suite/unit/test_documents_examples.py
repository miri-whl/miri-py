"""`AGENT_EXAMPLES.json` reads entry by entry, in every spelling publishers use.

Three score-engine readers share `ShippedExampleIndex`: MIRI-PY-016's
coherence rung reads the basenames, MIRI-PY-015's dependency clause the
`dependencies`, and the substance table's pointer row the pointers and
how many entries were written. These tests pin what each relies on.
"""

from __future__ import annotations

import pytest

from miri_framework.documents import ShippedExampleIndex
from miri_framework.json_types import JsonValue


def _index(document: JsonValue) -> ShippedExampleIndex:
    """Read a document that must read.

    Args:
        document: The index as a wheel writes it.

    Returns:
        The index.
    """
    index = ShippedExampleIndex.read(document)
    assert index is not None
    return index


@pytest.mark.unit
class TestEntries:
    """What one entry names, in each spelling."""

    def test_the_schema_shape_gives_its_file_and_path(self) -> None:
        """`file` is the name, `path` is where it is."""
        index = _index(
            {
                "examples": [
                    {
                        "file": "basic.py",
                        "path": "examples/basic.py",
                        "dependencies": ["yaml"],
                    }
                ]
            }
        )

        assert index.basenames() == ["basic.py"]
        assert index.pointers() == ["examples/basic.py"]
        assert index.dependencies() == {"basic.py": frozenset({"yaml"})}

    def test_a_bare_string_reads_as_a_path(self) -> None:
        """Its basename is the name, and it declares nothing."""
        index = _index({"examples": ["examples/quick.py"]})

        assert index.basenames() == ["quick.py"]
        assert index.pointers() == ["examples/quick.py"]
        assert index.dependencies() == {"quick.py": frozenset()}

    def test_filename_is_read_when_nothing_else_names_the_file(self) -> None:
        """Some publishers write only `filename`."""
        index = _index({"examples": [{"filename": "demo.py"}]})

        assert index.basenames() == ["demo.py"]
        assert index.pointers() == ["demo.py"]

    def test_an_entry_naming_no_file_is_skipped_but_counted(self) -> None:
        """The pointer row still counts it in its denominator."""
        index = _index({"examples": [{"dependencies": ["x"]}, 7, "a/b.py"]})

        assert index.basenames() == ["b.py"]
        assert index.written_count() == 3

    def test_a_dependency_that_is_not_a_string_is_left_out(self) -> None:
        """The rest of the entry's dependencies still count."""
        index = _index({"examples": [{"file": "a.py", "dependencies": ["yaml", 3]}]})

        assert index.dependencies() == {"a.py": frozenset({"yaml"})}


@pytest.mark.unit
class TestTheList:
    """Whether the document lists examples at all."""

    @pytest.mark.parametrize(
        ("document", "lists"),
        [
            ({"examples": []}, True),
            ({"examples": {"a.py": {}}}, False),
            ({"version": "1.0"}, False),
        ],
        ids=["empty-list", "object", "absent"],
    )
    def test_only_a_list_lists_examples(self, document: JsonValue, lists: bool) -> None:
        """An `examples` of another type lists nothing, and says so.

        Args:
            document: The index as written.
            lists: Whether it should count as listing examples.
        """
        index = _index(document)

        assert index.lists_examples() is lists
        assert index.basenames() == []

    def test_a_document_that_is_not_an_object_does_not_read(self) -> None:
        """The reader gives None, and the caller reports the shape."""
        assert ShippedExampleIndex.read(["a.py"]) is None
        assert ShippedExampleIndex.parse("{not json") is None
