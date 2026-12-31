"""Unit tests for the vendored check-definition registry."""

import pytest

from miri_framework.config import current
from miri_framework.engine import (
    CheckRegistry,
    CheckRegistryError,
    CheckStatus,
    Level,
    Severity,
    get_registry,
)


@pytest.fixture(scope="module")
def registry() -> CheckRegistry:
    """Load the vendored registry once per module."""
    return CheckRegistry.load()


@pytest.mark.unit
class TestCheckRegistryLoad:
    """Loading the vendored mirror and its invariants."""

    def test_loads_expected_number_of_checks(self, registry: CheckRegistry):
        """The active count is declared; the rest are withdrawn tombstones.

        A withdrawn check keeps its file and its id forever — 0.6.0 took
        MIRI-PY-016 into 014's T3, and 0.7.4 took MIRI-PY-010 when
        api-graph.json was replaced by a SCIP code index. So the mirror
        is always larger than the active set.

        This asserted `active + 1`, which encoded "exactly one check has
        ever been withdrawn" and broke the moment a second was. The gap
        is now checked against what the definitions actually say, so the
        next withdrawal needs no edit here — and the assertion is
        stronger, because it also catches a definition in neither state.
        """
        active = registry.active()
        withdrawn = [d for d in registry if d.status is not CheckStatus.ACTIVE]

        assert len(active) == current().expected_active_checks
        assert len(registry) == len(active) + len(withdrawn)
        assert all(d.status is CheckStatus.WITHDRAWN for d in withdrawn)

    def test_active_weights_sum_to_total(self, registry: CheckRegistry):
        """Active check weights sum to exactly 100 points."""
        assert registry.total_active_weight() == current().expected_total_weight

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
        # 3 -> 4 at 0.5.0; 4 -> 5 at 0.6.0, absorbing half of withdrawn
        # 016's weight (the other half landed on 014).
        assert check.weight == 5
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
        # check_count records synced FILES; withdrawn ids ride along.
        assert provenance.check_count == len(registry)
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

    def test_population_is_reported_only_when_defined(
        self, registry: CheckRegistry
    ) -> None:
        """A count of zero is a population; a check without a unit has none.

        Args:
            registry: The vendored definitions.
        """
        assert registry.get("MIRI-PY-015").severity.population(0) == 0
        assert registry.get("MIRI-PY-001").severity.population(3) is None

    def test_population_units_are_a_minority(self, registry: CheckRegistry):
        """Only per-instance checks define populations (16 at 0.6.0:
        the 0.5.0 fifteen plus 043's delta population)."""
        with_population = [
            check.id
            for check in registry.active()
            if check.severity.population_unit is not None
        ]
        assert len(with_population) == 16


@pytest.mark.unit
class TestDefinitionsIntegrity:
    """The definitions must verify before anything is scored against them.

    This tested a hash we computed over a mirror we vendored. The
    definitions now come from the standard's installed package, which
    verifies itself: `verify_content()` recomputes the digest its own
    manifest declares. The guarantee moved earlier and got stronger —
    the resolver checks the wheel digest the release published, before
    a byte reaches site-packages.
    """

    def test_the_installed_package_verifies_itself(self):
        """The shipped files match the digest the manifest declares."""
        import miri_standard_checks

        assert miri_standard_checks.verify_content()
        assert (
            miri_standard_checks.content_digest()
            == miri_standard_checks.manifest()["content_sha256"]
        )

    def test_the_registry_records_what_the_package_declares(self):
        """Provenance is the package's account of itself, not ours."""
        import miri_standard_checks

        manifest = miri_standard_checks.manifest()
        provenance = CheckRegistry.load().provenance
        assert provenance.commit_sha == manifest["checks_commit_sha"]
        assert provenance.standard_version == manifest["standard_version"]
        assert provenance.content_sha256 == manifest["content_sha256"]
        assert (
            provenance.checklist_version
            == (miri_standard_checks.families()["MIRI-PY"]["checklist_version"])
        )

    def test_a_package_that_fails_its_own_digest_does_not_load(self, monkeypatch):
        """Definitions that do not verify must not be scored against."""
        import miri_standard_checks

        from miri_framework.engine import families as families_module

        monkeypatch.setattr(miri_standard_checks, "verify_content", lambda: False)
        with pytest.raises(families_module.CheckRegistryError, match="content digest"):
            families_module.family_source(families_module.CheckTarget.PYTHON_WHEEL)

    @pytest.mark.parametrize("field", ["checks_commit_sha", "content_sha256"])
    def test_a_package_other_than_the_pinned_one_does_not_load(
        self, monkeypatch, field
    ):
        """A rewritten manifest verifies against itself, but not against the pin.

        `content_sha256` does not cover manifest.json, so a manifest with
        another commit, or with the digest of edited definitions, passes
        the package's own check. The product's pin is what it fails.
        """
        import miri_standard_checks

        from miri_framework.engine import families as families_module

        forged = {**miri_standard_checks.manifest(), field: "0" * 40}
        monkeypatch.setattr(miri_standard_checks, "manifest", lambda: forged)
        # As a package whose definitions and digest were rewritten
        # together does: its own check passes.
        monkeypatch.setattr(miri_standard_checks, "verify_content", lambda: True)
        with pytest.raises(families_module.CheckRegistryError, match="tested against"):
            families_module.family_source(families_module.CheckTarget.PYTHON_WHEEL)

    def test_a_product_that_pins_nothing_trusts_the_package(self, monkeypatch):
        """The pin is the product's to give; without one, the digest check stands."""
        import dataclasses

        import miri_standard_checks

        from miri_framework import config
        from miri_framework.engine import families as families_module

        unpinned = dataclasses.replace(current(), standard_pin=None)
        monkeypatch.setattr(config, "_current", unpinned)
        forged = {**miri_standard_checks.manifest(), "checks_commit_sha": "0" * 40}
        monkeypatch.setattr(miri_standard_checks, "manifest", lambda: forged)
        directory, provenance = families_module.family_source(
            families_module.CheckTarget.PYTHON_WHEEL
        )
        assert provenance.commit_sha == "0" * 40

    def test_the_product_pins_the_installed_package(self):
        """miri.yaml's pin is the package installed beside it.

        `make sync-checks` writes both; a sync that moved one and not the
        other fails here rather than at a user's first score.
        """
        import miri_standard_checks

        manifest = miri_standard_checks.manifest()
        pin = current().standard_pin
        assert pin is not None
        assert pin.checks_commit_sha == manifest["checks_commit_sha"]
        assert pin.content_sha256 == manifest["content_sha256"]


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
