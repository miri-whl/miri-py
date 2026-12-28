"""Every answer about a package carries that package's identity.

The provider used to copy `package`, `purl` and `purl_mismatch` from one
record to the next at each call site, so a new view could drop one of
them and still type-check. The records now build the answers themselves.
"""

from __future__ import annotations

from typing import Final

import pytest

from miri_framework.mcp.documents import _ApiGraphSlice, _RawIndexEntry
from miri_framework.mcp.envelope import (
    MAX_INDEX_ENTRIES,
    MAX_PATTERN_ENTRIES,
    ApiIndexEntry,
    ApiIndexEnvelope,
    DocumentEnvelope,
    GraphEnvelope,
    PatternsEnvelope,
    Resolution,
)
from miri_py.features.consume.engine.provider.inventory import ResolvedPackage

PACKAGE: Final[str] = "thing"
PURL: Final[str] = "pkg:pypi/thing@1.0.0"
CLAIMED: Final[str] = "pkg:pypi/other@9.9.9"
DOCUMENT: Final[str] = "usage-patterns.json"
SYMBOL: Final[str] = "Thing.run"
OVER_THE_CAP: Final[int] = 3

RESOLVED: Final[ResolvedPackage] = ResolvedPackage(
    package=PACKAGE, distribution_name="thing", version="1.0.0", purl=PURL
)
#: A document whose publisher claims another package's purl.
SERVED: Final[DocumentEnvelope] = DocumentEnvelope(
    package=PACKAGE, purl=PURL, name=DOCUMENT, purl_mismatch=CLAIMED
)


@pytest.mark.unit
class TestAViewKeepsItsDocumentsIdentity:
    """A derived view carries the purl and the rejected claim."""

    @pytest.mark.parametrize(
        "view",
        [
            PatternsEnvelope.from_document(SERVED, []),
            ApiIndexEnvelope.from_document(SERVED, {}),
            GraphEnvelope.from_document(
                SERVED, SYMBOL, 1, _ApiGraphSlice().neighbourhood(SYMBOL, 1)
            ),
        ],
        ids=["patterns", "api-index", "graph"],
    )
    def test_the_view_names_the_package_and_the_dispute(
        self, view: PatternsEnvelope | ApiIndexEnvelope | GraphEnvelope
    ) -> None:
        """All three facts survive, on each view."""
        assert view.package == PACKAGE
        assert view.identity() == PURL
        assert view.disputed_identity() == CLAIMED

    def test_patterns_count_what_the_cap_cut(self) -> None:
        """`matched` is the count before the cap."""
        selected = MAX_PATTERN_ENTRIES + OVER_THE_CAP

        view = PatternsEnvelope.from_document(SERVED, [str(n) for n in range(selected)])

        assert view.matched == selected
        assert view.patterns == [str(n) for n in range(MAX_PATTERN_ENTRIES)]
        assert view.truncated

    def test_the_index_keeps_the_first_entries_in_order(self) -> None:
        """The cap cuts from the end, so the publisher's order holds."""
        selected = MAX_INDEX_ENTRIES + OVER_THE_CAP
        names = [f"s{n}" for n in reversed(range(selected))]

        view = ApiIndexEnvelope.from_document(
            SERVED, {name: ApiIndexEntry() for name in names}
        )

        assert view.matched == selected
        assert list(view.entries) == names[:MAX_INDEX_ENTRIES]

    def test_a_missing_part_is_an_identified_absence(self) -> None:
        """The absence names the document it was looked for in."""
        absent = SERVED.declares_no("patterns")

        assert absent.identity() == PURL
        assert absent.package == PACKAGE
        assert absent.name == DOCUMENT
        assert absent.reason == "usage-patterns.json declares no patterns"


@pytest.mark.unit
class TestAResolvedPackageStampsItsAnswers:
    """Each answer a resolved package builds carries its derived purl."""

    def test_the_list_row_is_the_package(self) -> None:
        """Every identity field reaches the row."""
        row = RESOLVED.row([DOCUMENT])

        assert (row.package, row.distribution_name) == (PACKAGE, "thing")
        assert (row.version, row.purl) == ("1.0.0", PURL)
        assert row.documents == [DOCUMENT]

    def test_an_absent_document_is_identified(self) -> None:
        """An absence says whose document is missing."""
        absent = RESOLVED.ships_no(DOCUMENT)

        assert (absent.package, absent.identity()) == (PACKAGE, PURL)
        assert absent.reason == f"package ships no {DOCUMENT}"

    def test_a_resolution_is_identified(self) -> None:
        """The symbol answer names its package."""
        answer = RESOLVED.resolving(SYMBOL, Resolution(found=True))

        assert (answer.package, answer.identity()) == (PACKAGE, PURL)
        assert (answer.symbol, answer.resolution.found) == (SYMBOL, True)

    @pytest.mark.parametrize(
        ("claim", "reported"),
        [(CLAIMED, CLAIMED), (PURL, ""), ("", "")],
        ids=["another package", "itself", "no claim"],
    )
    def test_a_served_document_reports_only_a_false_claim(
        self, claim: str, reported: str
    ) -> None:
        """The derived purl is served, whatever the document claims."""
        served = RESOLVED.serving(DOCUMENT, {"identity": {"purl": claim}})

        assert served.identity() == PURL
        assert served.disputed_identity() == reported


@pytest.mark.unit
def test_an_index_entry_omits_what_the_producer_left_empty() -> None:
    """An empty signature or file is absent on the wire, not blank."""
    entry = _RawIndexEntry(type="class", purpose="Runs", signature="", file="")

    routed = entry.routed("", SYMBOL, None)

    assert (routed.type, routed.purpose) == ("class", "Runs")
    assert routed.signature is None
    assert routed.file is None
    assert routed.signature_disputed is None
