"""The conformance receipt, written and read back through one model.

The writer used to build a nested dict literal and the reader walked it
back with `isinstance` checks and `.get(key, 0)`. A receipt that bound
to its wheel but carried no `conformance` therefore verified as a claim
of 0% — the "not measured" defect, inside the one document whose whole
purpose is to be refusable.
"""

from __future__ import annotations

import json
from typing import Final

import pytest

from miri_framework.reporting.lint_report import LintReport
from miri_py.features.score.engine.receipt import (
    RECEIPT_FILENAME,
    ConformanceReceipt,
    content_digest,
    verify_receipt,
)

DIST_INFO: Final[str] = "pkg-1.0.dist-info"
SHIPPED: Final[str] = (
    "pkg/__init__.py,sha256=aaaa,10\n" f"{DIST_INFO}/METADATA,sha256=bbbb,20\n"
)
#: RECORD as the installer sees it: what the wheel ships, plus the two
#: members that cannot carry their own hash.
RECORD: Final[str] = (
    SHIPPED + f"{DIST_INFO}/{RECEIPT_FILENAME},sha256=cccc,30\n"
    f"{DIST_INFO}/RECORD,,\n"
)
PUBLISHED_KEYS: Final[list[str]] = [
    "schema_version",
    "issuer",
    "tool",
    "checklist",
    "run",
    "result",
    "binds_to",
    "generated_at",
]


def _report() -> LintReport:
    """A scored report with every field the receipt copies set.

    Returns:
        The report.
    """
    return LintReport.model_validate(
        {
            "linter": {"name": "miri-py", "version": "0.11.3"},
            "checklist": {
                "standard_version": "0.7.4",
                "checklist_version": "3",
                "checks_commit_sha": "abc123def456",
            },
            "run": {"execution": True, "network": False, "previous_releases": 0},
            "scores": {
                "conformance": 87,
                "effective_denominator": 48.0,
                "grade": "B",
                "health": 99.5,
                "is_conforming": True,
                "core_conforming": True,
                "undetermined": 3,
                "core_undetermined": 1,
            },
            "must_failures": ["A-FAILED-MUST"],
            "generated_at": "2026-12-15T00:00:00Z",
        }
    )


def _binding_digest() -> str:
    """The digest a receipt in this wheel must carry to bind.

    Returns:
        The content digest over what the wheel ships.
    """
    return content_digest(SHIPPED, excluding=frozenset())


@pytest.mark.unit
class TestAWrittenReceiptReadsBack:
    """What the writer writes, the reader accepts, and vice versa."""

    def test_it_binds_and_carries_the_claim(self) -> None:
        """A fresh receipt verifies against its own wheel."""
        # Arrange
        receipt = ConformanceReceipt.of(_report(), _binding_digest())
        raw = json.dumps(receipt.as_document(), indent=2)

        # Act
        verdict = verify_receipt(RECORD, raw)

        # Assert
        assert verdict.parsed
        assert verdict.binds
        assert verdict.conformance == 87
        assert verdict.denominator == 48.0
        assert verdict.checklist_sha == "abc123def456"

    def test_the_core_claim_says_what_it_did_not_look_at(self) -> None:
        """Core-conforming with a Core MUST unassessed, said in the receipt."""
        # Arrange
        report = _report()

        # Act
        result = ConformanceReceipt.of(report, _binding_digest()).result

        # Assert
        assert result.core_conforming
        assert result.unassessed_core_musts == 1

    def test_a_receipt_from_before_the_core_count_still_reads(self) -> None:
        """Wheels built by 0.14.0 carry no count, and it is not read as 0."""
        # Arrange
        document = ConformanceReceipt.of(_report(), _binding_digest()).as_document()
        result = document["result"]
        assert isinstance(result, dict)
        del result["unassessed_core_musts"]
        raw = json.dumps(document)

        # Act
        verdict = verify_receipt(RECORD, raw)

        # Assert
        assert verdict.binds
        receipt = ConformanceReceipt.model_validate_json(raw)
        assert receipt.result.unassessed_core_musts is None

    def test_the_published_keys_keep_their_order(self) -> None:
        """RECORD hashes the bytes, so key order is part of the format."""
        # Arrange
        receipt = ConformanceReceipt.of(_report(), _binding_digest())

        # Act
        keys = list(receipt.as_document())

        # Assert
        assert keys == PUBLISHED_KEYS

    def test_a_changed_build_does_not_bind(self) -> None:
        """One shipped byte different and the receipt describes another wheel."""
        # Arrange
        receipt = ConformanceReceipt.of(_report(), _binding_digest())
        raw = json.dumps(receipt.as_document())
        rebuilt = RECORD.replace("sha256=aaaa", "sha256=ffff")

        # Act
        verdict = verify_receipt(rebuilt, raw)

        # Assert
        assert verdict.parsed
        assert not verdict.binds
        assert verdict.reason == "content digest differs"


@pytest.mark.unit
class TestAReceiptWithNoClaimClaimsNothing:
    """A receipt missing what it exists to carry is unreadable, not 0%."""

    def test_a_missing_conformance_is_not_zero(self) -> None:
        """Binding, but with no conformance: the old reader said 0%."""
        # Arrange
        document = ConformanceReceipt.of(_report(), _binding_digest()).as_document()
        result = document["result"]
        assert isinstance(result, dict)
        del result["conformance"]

        # Act
        verdict = verify_receipt(RECORD, json.dumps(document))

        # Assert
        assert not verdict.parsed
        assert verdict.conformance is None
        assert "result.conformance" in verdict.reason
        assert "0%" not in verdict.describe()

    def test_a_missing_binding_is_unreadable(self) -> None:
        """No `binds_to` at all is a malformed receipt, not an unbound one."""
        # Arrange
        document = ConformanceReceipt.of(_report(), _binding_digest()).as_document()
        del document["binds_to"]

        # Act
        verdict = verify_receipt(RECORD, json.dumps(document))

        # Assert
        assert verdict.present
        assert not verdict.parsed
        assert "binds_to" in verdict.reason

    def test_text_that_is_not_json_is_unreadable(self) -> None:
        """Garbage in the receipt member is reported, not raised."""
        # Arrange
        raw = "not json"

        # Act
        verdict = verify_receipt(RECORD, raw)

        # Assert
        assert verdict.present
        assert not verdict.parsed
        assert verdict.reason

    def test_no_receipt_claims_no_number(self) -> None:
        """A wheel without a receipt has no conformance to report."""
        # Arrange
        raw = None

        # Act
        verdict = verify_receipt(RECORD, raw)

        # Assert
        assert not verdict.present
        assert verdict.conformance is None
        assert verdict.denominator is None
