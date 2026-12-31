"""The records of a judged program answer questions about themselves.

A `Ran` says how the program answered, an `AdvisorySource` whom it speaks
for, a `Described` document what it declares or leaves out, and a
`CliSubject` which previous release it was given.
"""

from __future__ import annotations

import json

import pytest

from miri_framework.json_types import JsonObject
from miri_framework.operators.cli_subject import (
    CliSubject,
    DescribeReading,
    Ran,
    read_describe,
)
from miri_framework.operators.described import AdvisorySource, Described, Support

OSV: JsonObject = {"type": "osv", "url": "https://osv.example/q", "ecosystem": "PyPI"}
TREE_ONLY: JsonObject = {**OSV, "authoritative": False}


@pytest.mark.unit
@pytest.mark.parametrize(
    ("status", "succeeded", "refused"),
    [(0, True, False), (1, False, False), (2, False, True)],
)
def test_an_exit_status_is_read_in_words(
    status: int, succeeded: bool, refused: bool
) -> None:
    """Only 0 succeeds, and only a usage error is a refusal."""
    ran = Ran(status, "", "")

    assert ran.succeeded() is succeeded
    assert ran.refused() is refused


@pytest.mark.unit
class TestAdvisorySource:
    """Whom one source speaks for."""

    @pytest.mark.parametrize(
        ("written", "expected"),
        [("osv", False), ("osv-local", True), ("osv-internal", True), ("odd", False)],
    )
    def test_a_private_source_is_the_tools_own(
        self, written: str, expected: bool
    ) -> None:
        """A type outside the vocabulary is nobody's."""
        assert AdvisorySource.model_validate({"type": written}).is_own() is expected

    def test_only_public_osv_needs_an_ecosystem(self) -> None:
        """An archive of the tool's own holds only its own records."""
        unscoped = AdvisorySource.model_validate({"type": "osv"})
        archive = AdvisorySource.model_validate({"type": "osv-local"})

        assert unscoped.lacks_an_ecosystem()
        assert not AdvisorySource.model_validate(OSV).lacks_an_ecosystem()
        assert not archive.lacks_an_ecosystem()

    def test_a_source_for_the_dependency_tree_may_name_any_ecosystem(self) -> None:
        """Only a source that covers the tool can misplace it."""
        own = AdvisorySource.model_validate(OSV)

        assert own.misplaces_the_tool("npm")
        assert own.misplaces_the_tool(None)
        assert not own.misplaces_the_tool("PyPI")
        assert not AdvisorySource.model_validate(TREE_ONLY).misplaces_the_tool("npm")


@pytest.mark.unit
class TestDescribed:
    """What a document declares, and what it leaves out."""

    def test_an_unreadable_entry_is_still_a_declaration(self) -> None:
        """A malformed entry is its own problem, not a missing array."""
        assert Described().declares_no_source()
        assert Described.model_validate({"advisory_sources": []}).declares_no_source()
        assert not Described.model_validate(
            {"advisory_sources": ["text"]}
        ).declares_no_source()

    def test_the_authorities_are_the_sources_that_cover_the_tool(self) -> None:
        """A source for the dependency tree is declared and is no authority."""
        document = Described.model_validate({"advisory_sources": [OSV, TREE_ONLY]})

        assert len(document.sources()) == 2
        assert document.authorities() == [document.sources()[0]]

    def test_no_support_block_reads_as_an_empty_one(self) -> None:
        """The rules after the support check needn't ask whether it is there."""
        assert Described().support_block() == Support()
        assert not Described().support_block().has_ended()

    def test_coverage_is_disclaimed_only_in_so_many_words(self) -> None:
        """An absent field means a source covers the tool."""
        assert not Described().disclaims_coverage()
        assert Described.model_validate(
            {"advisory_coverage": "none"}
        ).disclaims_coverage()

    def test_a_schema_version_that_differs_has_moved(self) -> None:
        """An absent version differs from a given one."""
        first = Described(schema_version="1")

        assert Described(schema_version="2").moves_the_schema(first)
        assert Described().moves_the_schema(first)
        assert not Described(schema_version="1").moves_the_schema(first)


@pytest.mark.unit
def test_a_subject_hands_on_the_previous_document() -> None:
    """No previous release and an unreadable one both give no document."""
    saved = read_describe(json.dumps({"commands": [{"name": "get"}]}))
    unread = DescribeReading(problem="not JSON")

    assert CliSubject(("tool",), previous=saved).previous_document() == saved.document
    assert CliSubject(("tool",), previous=unread).previous_document() is None
    assert CliSubject(("tool",)).previous_document() is None
