"""An outcome may carry any check id the standard's grammar allows.

`findings` kept its own list of families beside the grammar `models` uses,
so a check of a family the list lacked could be defined and never reported.
"""

from __future__ import annotations

import json
from typing import Final

import pytest
from pydantic import ValidationError

from miri_framework.engine.findings import CheckOutcome, OutcomeStatus, Violation
from miri_framework.engine.models import Severity
from miri_framework.mcp.aliases import StarExport
from miri_framework.mcp.source import _SourceScan

#: Every family check-v3.json names, with its extension namespace.
FAMILIES: Final[tuple[str, ...]] = (
    "PY",
    "PYX",
    "CLI",
    "CLIX",
    "MCP",
    "MCPX",
    "CONSUMER",
    "CONSUMERX",
    "SURFACE",
    "SURFACEX",
    "GEN",
    "GENX",
)


@pytest.mark.unit
class TestCheckIds:
    """One grammar for the ids of definitions, violations and outcomes."""

    @pytest.mark.parametrize("family", FAMILIES)
    def test_every_family_can_be_reported(self, family: str) -> None:
        """MCP, GEN and four extension families were refused.

        Args:
            family: The family's name within the id.
        """
        check_id = f"MIRI-{family}-001"

        violation = Violation(check_id=check_id, severity=Severity.LOW, message="m")
        outcome = CheckOutcome(check_id=check_id, status=OutcomeStatus.PASSED)

        assert violation.check_id == outcome.check_id == check_id

    @pytest.mark.parametrize(
        "check_id",
        [
            "",
            "PY-001",
            "MIRI-py-001",
            "MIRI-PY-1",
            "MIRI-PY-0001",  # id-audit: deliberate-unknown
        ],
    )
    def test_a_malformed_id_is_refused(self, check_id: str) -> None:
        """Any family is allowed; any spelling is not.

        Args:
            check_id: An id outside the grammar.
        """
        with pytest.raises(ValidationError):
            CheckOutcome(check_id=check_id, status=OutcomeStatus.PASSED)


@pytest.mark.unit
class TestAScanIsWrittenInOneOrder:
    """The stored scan of a package is the same from run to run."""

    def test_star_exports_are_sorted(self) -> None:
        """A set's order follows the interpreter's random hash seed."""
        names = [f"name_{letter}" for letter in "hgfedcba"]
        scan = _SourceScan(
            star_exports={"m": StarExport(names=frozenset(names)), "n": StarExport()}
        )

        written = scan.model_dump_json()

        exported = json.loads(written)["star_exports"]
        assert exported["m"][0] == sorted(names)
        assert exported["n"][0] is None
        assert _SourceScan.model_validate_json(written) == scan
