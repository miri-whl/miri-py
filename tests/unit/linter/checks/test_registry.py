"""Unit tests for the vendored check-definition registry."""

import pytest

from miri_py.linter.checks import (
    CheckRegistry,
    CheckRegistryError,
    CheckStatus,
    Level,
    Severity,
    get_registry,
)
from miri_py.linter.checks.constants import (
    EXPECTED_ACTIVE_CHECKS,
    EXPECTED_TOTAL_WEIGHT,
)


@pytest.fixture(scope="module")
def registry() -> CheckRegistry:
    """Load the vendored registry once per module."""
    return CheckRegistry.load()


@pytest.mark.unit
class TestCheckRegistryLoad:
    """Loading the vendored mirror and its invariants."""

    def test_loads_expected_number_of_checks(self, registry: CheckRegistry):
        """The mirror carries exactly the checklist's 40 active checks."""
        assert len(registry) == EXPECTED_ACTIVE_CHECKS
        assert len(registry.active()) == EXPECTED_ACTIVE_CHECKS

    def test_active_weights_sum_to_total(self, registry: CheckRegistry):
        """Active check weights sum to exactly 100 points."""
        assert registry.total_active_weight() == EXPECTED_TOTAL_WEIGHT

    def test_invariants_hold(self, registry: CheckRegistry):
        """The loaded mirror passes all checklist invariants."""
        assert registry.verify_invariants() == []

    def test_all_ids_are_python_namespace(self, registry: CheckRegistry):
        """Every vendored check targets python-wheel with a MIRI-PY id."""
        for check in registry:
            assert check.id.startswith("MIRI-PY-")
            assert check.target == "python-wheel"

    def test_get_registry_returns_singleton(self):
        """get_registry returns one process-wide instance."""
        assert get_registry() is get_registry()


@pytest.mark.unit
class TestCheckLookup:
    """Lookup semantics of the registry."""

    def test_lookup_by_stable_id(self, registry: CheckRegistry):
        """A definition is retrievable by its stable MIRI-PY id."""
        check = registry.get("MIRI-PY-015")
        assert check.name == "Examples runnable"
        assert check.level is Level.MUST
        # 3 -> 4 at 0.5.0: one of the six points freed by gating
        # MIRI-PY-001..003 landed here, with the other five on 007 (+2),
        # 008 (+2) and 014 (+1).
        assert check.weight == 4
        assert check.status is CheckStatus.ACTIVE

    def test_standard_severity_is_authoritative(self, registry: CheckRegistry):
        """Severity and violation unit come from the standard definition."""
        # The Wheel A/B worked example depends on exactly this assignment:
        # MIRI-PY-015 is MEDIUM per failing example.
        check = registry.get("MIRI-PY-015")
        assert check.severity.default is Severity.MEDIUM
        assert check.severity.default.numeric == 3
        assert "each example" in check.severity.violation_unit

    def test_unknown_id_raises(self, registry: CheckRegistry):
        """Looking up an unknown id raises CheckRegistryError."""
        with pytest.raises(CheckRegistryError, match="unknown check id"):
            registry.get("MIRI-PY-999")  # id-audit: deliberate-unknown

    def test_contains(self, registry: CheckRegistry):
        """Membership works for python ids and rejects other namespaces."""
        assert "MIRI-PY-001" in registry
        assert "MIRI-CLI-001" not in registry

    def test_conditional_checks_flagged(self, registry: CheckRegistry):
        """Conditional checks are flagged per the checklist."""
        # 009 (migration guide), 024/025 (SBOM) are conditional per the checklist.
        assert registry.get("MIRI-PY-009").conditional is True
        assert registry.get("MIRI-PY-024").conditional is True
        assert registry.get("MIRI-PY-001").conditional is False


@pytest.mark.unit
class TestProvenance:
    """Provenance record contents."""

    def test_provenance_is_populated(self, registry: CheckRegistry):
        """The provenance record identifies the pinned upstream state."""
        provenance = registry.provenance
        assert provenance.upstream_repo == "miri-whl/miri-standard"
        assert len(provenance.commit_sha) == 40
        assert provenance.check_count == EXPECTED_ACTIVE_CHECKS
        assert provenance.checklist_version
        assert len(provenance.content_sha256) == 64


@pytest.mark.unit
class TestSeverityNumeric:
    """Severity numeric mapping."""

    def test_numeric_values_match_standard(self):
        """Severity numeric values are 1-5 in standard order."""
        assert [severity.numeric for severity in Severity] == [1, 2, 3, 4, 5]


@pytest.mark.unit
class TestPopulationUnits:
    """Standard-defined population denominators (count-normalization response §2)."""

    def test_examples_check_defines_population_unit(self, registry: CheckRegistry):
        """MIRI-PY-015's denominator is the standard's, not ours."""
        spec = registry.get("MIRI-PY-015").severity
        assert spec.population_unit is not None
        assert "AGENT_EXAMPLES.json" in spec.population_unit

    def test_singleton_checks_define_no_population_unit(self, registry: CheckRegistry):
        """Per-artifact checks carry no denominator to invent density from."""
        assert registry.get("MIRI-PY-001").severity.population_unit is None
        assert registry.get("MIRI-PY-023").severity.population_unit is None

    def test_population_units_are_a_minority(self, registry: CheckRegistry):
        """Only per-instance checks define populations (15 per the response)."""
        with_population = [
            check.id
            for check in registry.active()
            if check.severity.population_unit is not None
        ]
        assert len(with_population) == 15


@pytest.mark.unit
class TestMirrorIntegrity:
    """The provenance content hash gates every load (CI inherits this)."""

    def test_vendored_mirror_matches_provenance_hash(self):
        """Recomputing the mirror hash reproduces the recorded value."""
        from importlib import resources

        from miri_py.linter.checks import constants as checks_constants
        from miri_py.linter.checks.registry import _mirror_content_hash

        data_dir = (
            resources.files("miri_py.linter.checks") / checks_constants.DATA_DIR_NAME
        )
        registry = CheckRegistry.load()
        assert _mirror_content_hash(data_dir) == registry.provenance.content_sha256

    def test_tampered_mirror_fails_load(self, monkeypatch):
        """A mirror whose content diverges from provenance must not load."""
        from miri_py.linter.checks import registry as registry_module

        monkeypatch.setattr(
            registry_module, "_mirror_content_hash", lambda data_dir: "0" * 64
        )
        with pytest.raises(registry_module.CheckRegistryError, match="provenance"):
            CheckRegistry.load()


@pytest.mark.unit
class TestEnrichedDefinitions:
    """The re-synced mirror carries the standard's normative fields."""

    def test_every_definition_carries_firing_clauses(self, registry: CheckRegistry):
        """rationale, fires_when, remediation, and urls are populated."""
        for check in registry:
            assert check.rationale, check.id
            assert check.fires_when, check.id
            assert check.remediation, check.id
            assert check.urls.definition.startswith("https://"), check.id
            assert check.urls.html.startswith("https://"), check.id

    def test_011_defines_four_firing_clauses(self, registry: CheckRegistry):
        """The four MIRI-PY-011 clauses the implementation covers are normative."""
        assert len(registry.get("MIRI-PY-011").fires_when) == 4
