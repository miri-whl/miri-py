"""`lifecycle.json` reads field by field, and one bad field costs only itself.

The lifecycle checks read the document through `ShippedLifecycle`. It
used to be one strict model, so `"purl": 3` made every one of them answer
as if the wheel shipped no lifecycle at all. These tests pin the
field-level reading, the vocabularies the reader leaves to the checks,
and the "" an absent field reads as.
"""

from __future__ import annotations

import pytest

from miri_framework.documents import ShippedLifecycle
from miri_framework.json_types import JsonObject


def _lifecycle(document: JsonObject) -> ShippedLifecycle:
    """Read a document that must read.

    Args:
        document: The lifecycle as a wheel writes it.

    Returns:
        The lifecycle.
    """
    lifecycle = ShippedLifecycle.read(document)
    assert lifecycle is not None
    return lifecycle


@pytest.mark.unit
class TestOneBadFieldCostsOnlyItself:
    """The regression the field-by-field reading exists for."""

    def test_a_purl_of_the_wrong_type_leaves_the_rest_readable(self) -> None:
        """The support block still reads beside a broken identity field."""
        lifecycle = _lifecycle(
            {
                "identity": {"purl": 3, "distribution": "private"},
                "support": {"status": "active"},
            }
        )

        assert lifecycle.identity.purl == ""
        assert lifecycle.identity.written("purl") == 3
        assert lifecycle.identity.distribution == "private"
        assert lifecycle.support.status == "active"

    def test_a_block_of_the_wrong_type_reads_as_empty(self) -> None:
        """`support` as a string is a misread block, not a missing document."""
        lifecycle = _lifecycle({"support": "active", "vex": "https://x.test/vex"})

        assert lifecycle.misread("support")
        assert lifecycle.support.status == ""
        assert lifecycle.vex == "https://x.test/vex"

    def test_an_advisory_entry_that_is_not_an_object_is_left_out(self) -> None:
        """The entries beside it still count for MIRI-PY-021."""
        lifecycle = _lifecycle(
            {"advisory_sources": ["osv", {"type": "osv", "url": "https://osv.dev"}]}
        )

        assert [source.type for source in lifecycle.advisory_sources] == ["osv"]
        assert [item.index for item in lifecycle.dropped("advisory_sources")] == [0]


@pytest.mark.unit
class TestVocabulariesAreTheChecks:
    """A value outside the schema's enum loads, so a check can name it."""

    def test_a_status_outside_the_enum_loads(self) -> None:
        """MIRI-PY-033 reports it; the reader must not refuse it."""
        assert _lifecycle({"support": {"status": "abandoned"}}).support.status == (
            "abandoned"
        )

    def test_an_absent_document_is_no_lifecycle(self) -> None:
        """The context relies on reading None as none shipped."""
        assert ShippedLifecycle.read(None) is None

    def test_absent_fields_read_as_empty(self) -> None:
        """Every check treats absent as ""."""
        lifecycle = _lifecycle({})

        assert (lifecycle.identity.purl, lifecycle.update_check.url) == ("", "")
        assert lifecycle.advisory_sources == ()


@pytest.mark.unit
class TestTheBlocksAnswerForThemselves:
    """Questions the checks ask of one block."""

    @pytest.mark.parametrize(
        ("distribution", "private"),
        [("private", True), ("Private", False), ("open-source", False), ("", False)],
    )
    def test_only_the_schema_spelling_is_private(
        self, distribution: str, private: bool
    ) -> None:
        """An unknown value is MIRI-PY-020's to report, not private.

        Args:
            distribution: The value as written.
            private: Whether it says the wheel is private.
        """
        lifecycle = _lifecycle({"identity": {"distribution": distribution}})

        assert lifecycle.identity.is_private() is private

    @pytest.mark.parametrize(
        ("kind", "url", "public"),
        [
            ("osv", "https://api.osv.dev/v1/query", True),
            ("osv", "https://osv.acme.example/v1/query", False),
            ("osv-internal", "https://api.osv.dev/v1/query", False),
            ("osv", "", False),
        ],
    )
    def test_public_osv_is_a_type_at_a_host(
        self, kind: str, url: str, public: bool
    ) -> None:
        """A mirror can know about a private package; the public one can't.

        Args:
            kind: The entry's type.
            url: Where it lives.
            public: Whether it is the public database.
        """
        lifecycle = _lifecycle({"advisory_sources": [{"type": kind, "url": url}]})

        assert lifecycle.advisory_sources[0].is_public_osv() is public

    @pytest.mark.parametrize(
        ("status", "replacement", "lacking"),
        [
            ("deprecated", "", True),
            ("eol", "", True),
            ("eol", "pkg:pypi/new", False),
            ("maintenance", "", False),
            ("abandoned", "", False),
        ],
    )
    def test_an_ended_package_must_name_a_successor(
        self, status: str, replacement: str, lacking: bool
    ) -> None:
        """Only the two statuses that end a package's life need one.

        Args:
            status: The support status.
            replacement: What supersedes the package.
            lacking: Whether a successor is missing.
        """
        support = _lifecycle(
            {"support": {"status": status, "replacement": replacement}}
        ).support

        assert support.lacks_replacement() is lacking
