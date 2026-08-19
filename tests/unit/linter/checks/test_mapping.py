"""Unit tests for the legacy-rule → standard-check mapping."""

import json
from pathlib import Path

import pytest

from miri_py.linter.checks import CheckRegistry
from miri_py.linter.checks.mapping import (
    LegacyDisposition,
    all_mapped_codes,
    check_id_for,
    legacy_codes_for,
    map_legacy,
    verify_mapping,
)

DEFINITIONS_DIR = (
    Path(__file__).resolve().parents[4]
    / "src"
    / "miri_py"
    / "linter"
    / "rules"
    / "definitions"
)


def declared_legacy_codes() -> set:
    """Every rule code declared in the legacy JSON definitions."""
    codes = set()
    for definition_file in DEFINITIONS_DIR.rglob("*.json"):
        data = json.loads(definition_file.read_text())
        for rule in data.get("rules", []):
            code = rule.get("code") or rule.get("id")
            if code:
                codes.add(code)
    return codes


@pytest.fixture(scope="module")
def registry() -> CheckRegistry:
    """Load the vendored registry once per module."""
    return CheckRegistry.load()


@pytest.mark.unit
class TestMappingCoverage:
    """Every legacy code has exactly one declared disposition."""

    def test_every_declared_code_is_mapped(self):
        """No legacy rule code may lack a disposition."""
        declared = declared_legacy_codes()
        missing = declared - all_mapped_codes()
        assert not missing, f"undeclared dispositions: {sorted(missing)}"

    def test_no_orphan_mappings(self):
        """The mapping names no codes that do not exist in the definitions."""
        orphans = all_mapped_codes() - declared_legacy_codes()
        assert not orphans, f"mapped but undeclared codes: {sorted(orphans)}"

    def test_mapping_consistent_with_registry(self, registry: CheckRegistry):
        """Every conformance target exists and is active; no double dispositions."""
        assert verify_mapping(registry) == []

    def test_unknown_code_raises(self):
        """An undeclared code raises instead of silently passing through."""
        with pytest.raises(KeyError, match="no declared disposition"):
            map_legacy("PEP999-001")


@pytest.mark.unit
class TestMappingSemantics:
    """Spot-checks of the disposition decisions."""

    def test_wheel_structure_rules_report_under_001(self):
        """PEP 427 structural rules all report under MIRI-PY-001."""
        assert check_id_for("PEP427-013") == "MIRI-PY-001"
        assert check_id_for("WHL-001") == "MIRI-PY-001"
        assert len(legacy_codes_for("MIRI-PY-001")) == 41

    def test_metadata_files_map_to_agent_metadata_checks(self):
        """The MIRI presence rules map onto checks 007-009."""
        assert check_id_for("MIRI-001") == "MIRI-PY-007"
        assert check_id_for("MIRI-002") == "MIRI-PY-008"
        assert check_id_for("MIRI-004") == "MIRI-PY-009"

    def test_version_rules_split_between_scheme_and_coherence(self):
        """PEP 440 format rules → 003; cross-file consistency → 012."""
        assert check_id_for("PEP440-001") == "MIRI-PY-003"
        assert check_id_for("PEP440-007") == "MIRI-PY-012"

    def test_security_rules_are_extension_candidates(self):
        """SEC rules await the PYX namespace; they never gate conformance."""
        mapping = map_legacy("SEC-001")
        assert mapping.disposition is LegacyDisposition.EXTENSION_CANDIDATE
        assert mapping.check_id is None

    def test_layout_opinions_stay_internal(self):
        """Structure opinions are internal-only, never standard-reported."""
        assert map_legacy("STRUCT-001").disposition is LegacyDisposition.INTERNAL
