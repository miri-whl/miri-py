"""`usage-patterns.json` reads pattern by pattern, and every pattern written counts.

The substance table's usage-patterns row reads the document through
`ShippedUsagePatterns`: how many patterns it lists, and how many of them
name a symbol of the package's surface. These tests pin both, for a
pattern that reads, one with a field of the wrong type, and one that
isn't an object at all.
"""

from __future__ import annotations

from typing import Final

import pytest

from miri_framework.documents import ShippedUsagePatterns
from miri_framework.json_types import JsonValue

#: The surface the tests join against.
SURFACE: Final[frozenset[str]] = frozenset({"Client", "connect"})


def _patterns(document: JsonValue) -> ShippedUsagePatterns:
    """Read a document that must read.

    Args:
        document: The patterns document as a wheel writes it.

    Returns:
        The document.
    """
    patterns = ShippedUsagePatterns.read(document)
    assert patterns is not None
    return patterns


@pytest.mark.unit
class TestPatterns:
    """What one pattern gives, and what is kept when part of it doesn't read."""

    def test_a_pattern_reads_its_schema_fields(self) -> None:
        """`id` reads as the identifier, and the rest by name."""
        document = _patterns(
            {
                "patterns": [
                    {
                        "id": "connect_basic",
                        "name": "Connect",
                        "description": "Open a client.",
                        "complexity": "beginner",
                        "category": "setup",
                        "code": "client = Client()",
                    }
                ]
            }
        )

        (pattern,) = document.patterns
        assert pattern.identifier == "connect_basic"
        assert pattern.complexity == "beginner"
        assert pattern.code == "client = Client()"
        assert document.naming(SURFACE) == 1

    def test_a_field_of_the_wrong_type_is_kept_and_the_pattern_still_reads(
        self,
    ) -> None:
        """The field reads as empty; the pattern counts and keeps its text."""
        document = _patterns({"patterns": [{"id": 3, "code": "Client()"}]})

        (pattern,) = document.patterns
        assert pattern.identifier == ""
        assert [item.field for item in pattern.unread()] == ["id"]
        assert pattern.written("id") == 3
        assert document.written_count() == 1
        assert document.naming(SURFACE) == 1

    def test_a_pattern_that_is_not_an_object_is_left_out_but_counted(
        self,
    ) -> None:
        """It is kept by index, and its value is judged as written."""
        document = _patterns(
            {"patterns": [{"code": "Client()"}, "connect first", 7, None]}
        )

        assert len(document.patterns) == 1
        assert [item.index for item in document.dropped("patterns")] == [1, 2, 3]
        assert document.written_count() == 4
        assert document.naming(SURFACE) == 2

    def test_a_pattern_naming_no_symbol_is_counted_but_not_named(self) -> None:
        """Filler counts as written; only a surface name makes it guidance."""
        document = _patterns({"patterns": [{"id": "x", "code": "1 + 1"}]})

        assert document.written_count() == 1
        assert document.naming(SURFACE) == 0

    def test_a_name_inside_a_longer_word_does_not_count(self) -> None:
        """`Clients` is not `Client`: the join is on whole words."""
        document = _patterns({"patterns": [{"code": "Clients = connected"}]})

        assert document.naming(SURFACE) == 0


@pytest.mark.unit
class TestTheList:
    """Whether the document lists patterns at all."""

    @pytest.mark.parametrize(
        "patterns",
        [
            pytest.param({"Client": {"code": "Client()"}}, id="object"),
            pytest.param("Client", id="string"),
            pytest.param(5, id="number"),
            pytest.param(True, id="true"),
            pytest.param(None, id="null"),
        ],
    )
    def test_patterns_that_are_not_a_list_list_none(
        self, patterns: JsonValue
    ) -> None:
        """The whole value is kept as unread, and nothing is counted.

        Args:
            patterns: `patterns` as written.
        """
        document = _patterns({"patterns": patterns})

        assert document.misread("patterns")
        assert document.written_count() == 0
        assert document.naming(SURFACE) == 0

    def test_absent_patterns_list_none(self) -> None:
        """A document without `patterns` reads, and lists nothing."""
        document = _patterns({"version": "1.0"})

        assert document.written_count() == 0

    def test_a_document_that_is_not_an_object_does_not_read(self) -> None:
        """The reader gives None, and the caller counts no patterns."""
        assert ShippedUsagePatterns.read([{"code": "Client()"}]) is None
        assert ShippedUsagePatterns.parse("{not json") is None
