"""Unit tests for the category A/B check implementations against fixture wheels."""

import hashlib
import json
import zipfile
from pathlib import Path

import pytest

from miri_framework.engine.models import CheckDefinition
from miri_framework.engine.rules import CheckImplementation, get_rules
from miri_py.features.score.engine import (
    CheckRegistry,
    OutcomeStatus,
    SkipReason,
    get_registry,
)
from miri_py.features.score.engine.runner import run_checks

WHEEL_NAME = "example_pkg-1.2.0-py3-none-any.whl"
DIST_INFO = "example_pkg-1.2.0.dist-info"
# Every fixture member carries this one stamp, the moment the metadata says it
# was generated. A stamp read from the clock made the archive depend on when
# it was written: a write that crossed a zip time step (two seconds) gave
# members two stamps, MIRI-PY-011 then took the build as dated today rather
# than reproducible, and failed the August generated_at as stale.
FIXTURE_DATE_TIME: tuple[int, int, int, int, int, int] = (2026, 8, 18, 12, 0, 0)
# The permission bits ZipFile.writestr gives a member named by a plain string.
FIXTURE_FILE_MODE = 0o600 << 16

VALID_MANIFEST = {
    "sdk_version": "1.2.0",
    "generated_at": "2026-08-18T12:00:00Z",
    "miri_version": "1.0",
    "quick_reference": {
        "primary_classes": [],
        "key_methods": [],
        "common_imports": [],
    },
    # Non-empty since 0.5.0: `sdk-manifest-v1` gained `minProperties: 1`
    # because an empty index satisfied MIRI-PY-007's clause vacuously —
    # the clause quantifies over entries, and there were none. Reported
    # by this project; the fixture had been shaped to the weaker rule.
    "api_index": {
        "greet": {
            "type": "function",
            "purpose": "Greet someone by name.",
        }
    },
}
VALID_PATTERNS = {
    "version": "1.0",
    "generated_at": "2026-08-18T12:00:00Z",
    # `patterns: []` until 0.5.0, when `usage-patterns-v1` gained
    # `minItems: 1` — the other half of the same finding as the empty
    # `api_index`. MIRI-PY-008's clause quantifies over patterns, so a
    # document declaring none satisfied it vacuously.
    "patterns": [
        {
            "id": "greet_basic",
            "name": "Greet someone",
            "description": "Call greet() with a name.",
            "complexity": "beginner",
            "category": "general",
            "code": "import example_pkg\n\nprint(example_pkg.__version__)\n",
        }
    ],
}


def build_wheel(tmp_path: Path, overrides: dict | None = None) -> Path:
    """Write a minimal conforming wheel; overrides replace/add/remove members.

    An override value of None removes the member entirely.
    """
    members: dict[str, str] = {
        # The package defines a real function because MIRI-PY-036
        # resolves every api_index entry against the installed surface,
        # and MIRI-PY-007 now requires the index to declare at least one
        # entry. An index naming nothing used to satisfy both.
        "example_pkg/__init__.py": (
            "__version__ = '1.2.0'\n\n\n"
            "def greet(name):\n"
            '    """Greet someone by name."""\n'
            "    return f'hello {name}'\n"
        ),
        "example_pkg/agent-metadata/sdk-manifest.json": json.dumps(VALID_MANIFEST),
        "example_pkg/agent-metadata/usage-patterns.json": json.dumps(VALID_PATTERNS),
        f"{DIST_INFO}/METADATA": (
            "Metadata-Version: 2.1\nName: example-pkg\nVersion: 1.2.0\n"
        ),
        f"{DIST_INFO}/WHEEL": (
            "Wheel-Version: 1.0\nGenerator: test\nRoot-Is-Purelib: true\n"
        ),
    }
    for member, content in (overrides or {}).items():
        if content is None:
            members.pop(member, None)
        else:
            members[member] = content

    record_lines = []
    for member, content in members.items():
        digest = hashlib.sha256(content.encode()).hexdigest()
        record_lines.append(f"{member},sha256={digest},{len(content)}")
    record_lines.append(f"{DIST_INFO}/RECORD,,")
    members[f"{DIST_INFO}/RECORD"] = "\n".join(record_lines) + "\n"

    wheel_path = tmp_path / WHEEL_NAME
    with zipfile.ZipFile(wheel_path, "w") as archive:
        for member, content in members.items():
            info = zipfile.ZipInfo(member, date_time=FIXTURE_DATE_TIME)
            info.external_attr = FIXTURE_FILE_MODE
            archive.writestr(info, content)
    return wheel_path


@pytest.fixture(scope="module")
def registry() -> CheckRegistry:
    """Load the vendored registry once per module."""
    return CheckRegistry.load()


def outcome_map(wheel_path: Path, registry: CheckRegistry) -> dict:
    """Run all checks and key the outcomes by check id."""
    return {outcome.check_id: outcome for outcome in run_checks(wheel_path, registry)}


def definition_of(check: CheckImplementation) -> CheckDefinition:
    """The standard's definition of the check one function implements.

    Args:
        check: The function its rule file binds.

    Returns:
        The definition, found by the binding rather than by a spelled id.
    """
    name = getattr(check, "__name__", "")
    return get_registry().get(get_rules().native_bindings()[name])


@pytest.mark.unit
class TestConformingWheel:
    """The minimal fixture wheel passes every implemented offline check."""

    def test_implemented_checks_pass(self, tmp_path: Path, registry: CheckRegistry):
        """Categories A/B pass on the conforming fixture."""
        outcomes = outcome_map(build_wheel(tmp_path), registry)
        for check_id in [
            "MIRI-PY-001",
            "MIRI-PY-002",
            "MIRI-PY-003",
            "MIRI-PY-006",
            "MIRI-PY-007",
            "MIRI-PY-008",
            # MIRI-PY-010 withdrawn at 0.7.4 with api-graph.json.
            "MIRI-PY-012",
            "MIRI-PY-013",
        ]:
            assert outcomes[check_id].status is OutcomeStatus.PASSED, check_id

    def test_full_coverage_with_honest_skips(
        self, tmp_path: Path, registry: CheckRegistry
    ):
        """Every active check reports; unimplemented ones skip, never pass."""
        outcomes = outcome_map(build_wheel(tmp_path), registry)
        # 40 -> 43 active at 0.6.0.
        assert len(outcomes) == 43
        assert outcomes["MIRI-PY-005"].skip_reason is SkipReason.NETWORK_UNAVAILABLE
        assert (
            outcomes["MIRI-PY-030"].skip_reason
            is SkipReason.PREVIOUS_RELEASE_UNAVAILABLE
        )

    def test_absent_migration_guide_is_conditional_skip(
        self, tmp_path: Path, registry: CheckRegistry
    ):
        """No migration guide → condition not applicable, full weight."""
        outcomes = outcome_map(build_wheel(tmp_path), registry)
        outcome = outcomes["MIRI-PY-009"]
        assert outcome.skip_reason is SkipReason.CONDITION_NOT_APPLICABLE
        assert outcome.counts_full_weight is True


@pytest.mark.unit
class TestStructureFailures:
    """MIRI-PY-001 failures."""

    def test_not_a_zip(self, tmp_path: Path, registry: CheckRegistry):
        """A non-zip file fails wheel structure."""
        bogus = tmp_path / WHEEL_NAME
        bogus.write_text("not a wheel")
        outcomes = outcome_map(bogus, registry)
        assert outcomes["MIRI-PY-001"].status is OutcomeStatus.FAILED

    def test_missing_record(self, tmp_path: Path, registry: CheckRegistry):
        """A wheel without RECORD fails structure with one violation."""
        wheel = build_wheel(tmp_path)
        # rebuild without RECORD
        stripped = tmp_path / "stripped.whl"
        with zipfile.ZipFile(wheel) as source, zipfile.ZipFile(stripped, "w") as target:
            for member in source.namelist():
                if not member.endswith("/RECORD"):
                    target.writestr(member, source.read(member))
        outcomes = outcome_map(stripped, registry)
        outcome = outcomes["MIRI-PY-001"]
        assert outcome.status is OutcomeStatus.FAILED
        assert len(outcome.violations) == 1  # per-artifact unit: one violation


@pytest.mark.unit
class TestMetadataFailures:
    """MIRI-PY-002/003 failures."""

    def test_name_mismatch_fails_metadata(
        self, tmp_path: Path, registry: CheckRegistry
    ):
        """A Name that doesn't match the filename distribution fails 002."""
        wheel = build_wheel(
            tmp_path,
            {
                f"{DIST_INFO}/METADATA": "Metadata-Version: 2.1\nName: other-pkg\nVersion: 1.2.0\n"
            },
        )
        outcomes = outcome_map(wheel, registry)
        assert outcomes["MIRI-PY-002"].status is OutcomeStatus.FAILED

    def test_invalid_version_fails_scheme(
        self, tmp_path: Path, registry: CheckRegistry
    ):
        """A non-PEP-440 version fails 003."""
        wheel = build_wheel(
            tmp_path,
            {
                f"{DIST_INFO}/METADATA": "Metadata-Version: 2.1\nName: example-pkg\nVersion: not.a.version.ever!\n"
            },
        )
        outcomes = outcome_map(wheel, registry)
        assert outcomes["MIRI-PY-003"].status is OutcomeStatus.FAILED


@pytest.mark.unit
class TestAgentMetadataFailures:
    """MIRI-PY-006/007/012/013 failures with per-instance violation counts."""

    def test_missing_agent_metadata_dir(self, tmp_path: Path, registry: CheckRegistry):
        """Removing agent-metadata/ fails 006 and 007/008 report missing files."""
        wheel = build_wheel(
            tmp_path,
            {
                "example_pkg/agent-metadata/sdk-manifest.json": None,
                "example_pkg/agent-metadata/usage-patterns.json": None,
            },
        )
        outcomes = outcome_map(wheel, registry)
        assert outcomes["MIRI-PY-006"].status is OutcomeStatus.FAILED
        assert outcomes["MIRI-PY-007"].status is OutcomeStatus.FAILED

    def test_schema_violations_counted_per_error(
        self, tmp_path: Path, registry: CheckRegistry
    ):
        """Each schema violation in sdk-manifest.json is one violation."""
        broken = dict(VALID_MANIFEST)
        del broken["miri_version"]
        del broken["api_index"]
        wheel = build_wheel(
            tmp_path,
            {"example_pkg/agent-metadata/sdk-manifest.json": json.dumps(broken)},
        )
        outcomes = outcome_map(wheel, registry)
        outcome = outcomes["MIRI-PY-007"]
        assert outcome.status is OutcomeStatus.FAILED
        assert len(outcome.violations) == 2  # one per missing required field

    def test_version_mismatch_counted_per_file(
        self, tmp_path: Path, registry: CheckRegistry
    ):
        """Each file with a mismatched sdk_version is one violation of 012."""
        stale = dict(VALID_MANIFEST, sdk_version="1.1.0")
        wheel = build_wheel(
            tmp_path,
            {"example_pkg/agent-metadata/sdk-manifest.json": json.dumps(stale)},
        )
        outcomes = outcome_map(wheel, registry)
        outcome = outcomes["MIRI-PY-012"]
        assert outcome.status is OutcomeStatus.FAILED
        assert len(outcome.violations) == 1
        assert "1.1.0" in outcome.violations[0].message

    def test_nan_rejected_by_json_hygiene(
        self, tmp_path: Path, registry: CheckRegistry
    ):
        """NaN in a metadata file violates strict RFC 8259 parsing (013)."""
        wheel = build_wheel(
            tmp_path,
            {
                "example_pkg/agent-metadata/api-graph.json": '{"version": "1.0", "nodes": NaN, "edges": []}'
            },
        )
        outcomes = outcome_map(wheel, registry)
        outcome = outcomes["MIRI-PY-013"]
        assert outcome.status is OutcomeStatus.FAILED
        assert outcome.population == 3  # three JSON files present


@pytest.mark.unit
class TestRequirementsDrivenSkips:
    """Skip semantics come from the definitions' requirements field."""

    def test_requirement_skips_use_mapped_reasons(
        self, tmp_path: Path, registry: CheckRegistry
    ):
        """Offline defaults skip by capability, with the standard's reasons."""
        outcomes = outcome_map(build_wheel(tmp_path), registry)
        assert outcomes["MIRI-PY-005"].skip_reason is SkipReason.NETWORK_UNAVAILABLE
        assert outcomes["MIRI-PY-026"].skip_reason is SkipReason.NETWORK_UNAVAILABLE
        assert (
            outcomes["MIRI-PY-034"].skip_reason
            is SkipReason.PREVIOUS_RELEASE_UNAVAILABLE
        )
        assert outcomes["MIRI-PY-015"].skip_reason is SkipReason.EXECUTION_DISABLED

    def test_normative_offline_fallback_for_migration_guide(
        self, tmp_path: Path, registry: CheckRegistry
    ):
        """009 runs offline despite its network requirement (response §2)."""
        outcomes = outcome_map(build_wheel(tmp_path), registry)
        assert (
            outcomes["MIRI-PY-009"].skip_reason is SkipReason.CONDITION_NOT_APPLICABLE
        )

    def test_static_checks_carry_no_requirements(self, registry: CheckRegistry):
        """The standard's static/dynamic split matches our implementations."""
        for check_id in ("MIRI-PY-001", "MIRI-PY-013", "MIRI-PY-021"):
            assert registry.get(check_id).requirements == []
        assert len(registry.get("MIRI-PY-030").requirements) == 1


@pytest.mark.unit
class TestDeclarativeBuild:
    """MIRI-PY-004's inside-the-wheel heuristic."""

    def test_generator_header_passes(self, tmp_path: Path, registry: CheckRegistry):
        """A present Generator header passes (benefit of the doubt)."""
        outcomes = outcome_map(build_wheel(tmp_path), registry)
        assert outcomes["MIRI-PY-004"].status is OutcomeStatus.PASSED

    def test_missing_generator_fails(self, tmp_path: Path, registry: CheckRegistry):
        """A WHEEL file without Generator is a violation."""
        wheel = build_wheel(
            tmp_path,
            {f"{DIST_INFO}/WHEEL": "Wheel-Version: 1.0\nRoot-Is-Purelib: true\n"},
        )
        outcomes = outcome_map(wheel, registry)
        assert outcomes["MIRI-PY-004"].status is OutcomeStatus.FAILED


@pytest.mark.unit
class TestSignedWheel:
    """MIRI-PY-001 must not flag PEP 427 signature companions of RECORD."""

    def test_record_signatures_are_not_unrecorded_members(
        self, tmp_path: Path, registry: CheckRegistry
    ):
        """RECORD.jws / RECORD.p are legitimately absent from RECORD."""
        wheel = build_wheel(tmp_path)
        with zipfile.ZipFile(wheel, "a") as archive:
            archive.writestr(f"{DIST_INFO}/RECORD.jws", '{"payload": "signature"}')
            archive.writestr(f"{DIST_INFO}/RECORD.p", "signature")
        outcome = outcome_map(wheel, registry)["MIRI-PY-001"]
        assert outcome.status is OutcomeStatus.PASSED, outcome.violations


@pytest.mark.unit
class TestTwoComponentVersion:
    """MIRI-PY-007 and 012 must both pass a two-component PEP 440 release."""

    def test_manifest_schema_and_coherence_accept_2_1(
        self, tmp_path: Path, registry: CheckRegistry
    ):
        """A wheel versioned 2.1 passes 007 (schema) and 012 (coherence)."""
        manifest = dict(VALID_MANIFEST, sdk_version="2.1")
        wheel = build_wheel(
            tmp_path,
            {
                "example_pkg/agent-metadata/sdk-manifest.json": json.dumps(manifest),
                f"{DIST_INFO}/METADATA": (
                    "Metadata-Version: 2.1\nName: example-pkg\nVersion: 2.1\n"
                ),
            },
        )
        outcomes = outcome_map(wheel, registry)
        assert outcomes["MIRI-PY-007"].status is OutcomeStatus.PASSED, outcomes[
            "MIRI-PY-007"
        ].violations
        assert outcomes["MIRI-PY-012"].status is OutcomeStatus.PASSED, outcomes[
            "MIRI-PY-012"
        ].violations


def _rewrite_member_times(
    wheel_path: Path, times: dict, default: tuple = FIXTURE_DATE_TIME
) -> None:
    """Rewrite a wheel so members carry explicit (non-reproducible) timestamps."""
    with zipfile.ZipFile(wheel_path) as source:
        contents = {
            info.filename: source.read(info.filename) for info in source.infolist()
        }
    with zipfile.ZipFile(wheel_path, "w") as target:
        for name, data in contents.items():
            info = zipfile.ZipInfo(name, date_time=times.get(name, default))
            target.writestr(info, data)


@pytest.mark.unit
class TestBuildWindow:
    """MIRI-PY-011's four standard firing clauses."""

    MANIFEST_MEMBER = "example_pkg/agent-metadata/sdk-manifest.json"
    PATTERNS_MEMBER = "example_pkg/agent-metadata/usage-patterns.json"

    def test_the_fixture_wheel_does_not_depend_on_the_clock(
        self, tmp_path: Path
    ) -> None:
        """Two builds are byte-identical, so the time of a run can't change a score.

        Args:
            tmp_path: Where to build the two wheels.
        """
        (tmp_path / "first").mkdir()
        (tmp_path / "second").mkdir()
        first = build_wheel(tmp_path / "first")
        second = build_wheel(tmp_path / "second")
        assert first.read_bytes() == second.read_bytes()
        with zipfile.ZipFile(first) as archive:
            stamps = {info.date_time for info in archive.infolist()}
        assert stamps == {FIXTURE_DATE_TIME}

    def test_absent_generated_at_fires(self, tmp_path: Path, registry: CheckRegistry):
        """Clause 1: a metadata document without generated_at is a violation."""
        manifest = {k: v for k, v in VALID_MANIFEST.items() if k != "generated_at"}
        wheel = build_wheel(tmp_path, {self.MANIFEST_MEMBER: json.dumps(manifest)})
        outcome = outcome_map(wheel, registry)["MIRI-PY-011"]
        assert outcome.status is OutcomeStatus.FAILED
        assert any("absent" in v.message for v in outcome.violations)

    def test_cross_file_spread_fires(self, tmp_path: Path, registry: CheckRegistry):
        """Clause 3: stamps from different generator runs (weeks apart) fire."""
        manifest = dict(VALID_MANIFEST, generated_at="2026-07-01T12:00:00Z")
        patterns = dict(VALID_PATTERNS, generated_at="2026-08-18T12:00:00Z")
        wheel = build_wheel(
            tmp_path,
            {
                self.MANIFEST_MEMBER: json.dumps(manifest),
                self.PATTERNS_MEMBER: json.dumps(patterns),
            },
        )
        outcome = outcome_map(wheel, registry)["MIRI-PY-011"]
        assert outcome.status is OutcomeStatus.FAILED
        assert any("spread" in v.message for v in outcome.violations)

    def test_timezone_offsets_are_normalized(
        self, tmp_path: Path, registry: CheckRegistry
    ):
        """Offset-carrying stamps of the same instant must not read as spread."""
        manifest = dict(VALID_MANIFEST, generated_at="2026-08-18T17:00:00+05:00")
        patterns = dict(VALID_PATTERNS, generated_at="2026-08-18T12:00:00Z")
        wheel = build_wheel(
            tmp_path,
            {
                self.MANIFEST_MEMBER: json.dumps(manifest),
                self.PATTERNS_MEMBER: json.dumps(patterns),
            },
        )
        outcome = outcome_map(wheel, registry)["MIRI-PY-011"]
        assert outcome.status is OutcomeStatus.PASSED, outcome.violations

    def test_stale_metadata_predating_build_fires(
        self, tmp_path: Path, registry: CheckRegistry
    ):
        """Clause 2: the standard's own example — metadata three weeks older
        than the build — must fail."""
        manifest = dict(VALID_MANIFEST, generated_at="2026-07-28T12:00:00Z")
        patterns = dict(VALID_PATTERNS, generated_at="2026-07-28T12:00:00Z")
        wheel = build_wheel(
            tmp_path,
            {
                self.MANIFEST_MEMBER: json.dumps(manifest),
                self.PATTERNS_MEMBER: json.dumps(patterns),
            },
        )
        _rewrite_member_times(wheel, {f"{DIST_INFO}/RECORD": (2026, 8, 18, 12, 0, 30)})
        outcome = outcome_map(wheel, registry)["MIRI-PY-011"]
        assert outcome.status is OutcomeStatus.FAILED
        assert any("predates" in v.message for v in outcome.violations)

    def test_postdated_metadata_fires(self, tmp_path: Path, registry: CheckRegistry):
        """Clause 4: metadata stamped after packaging fails."""
        manifest = dict(VALID_MANIFEST, generated_at="2026-09-30T12:00:00Z")
        patterns = dict(VALID_PATTERNS, generated_at="2026-09-30T12:00:00Z")
        wheel = build_wheel(
            tmp_path,
            {
                self.MANIFEST_MEMBER: json.dumps(manifest),
                self.PATTERNS_MEMBER: json.dumps(patterns),
            },
        )
        _rewrite_member_times(wheel, {f"{DIST_INFO}/RECORD": (2026, 8, 18, 12, 0, 30)})
        outcome = outcome_map(wheel, registry)["MIRI-PY-011"]
        assert outcome.status is OutcomeStatus.FAILED
        assert any("postdates" in v.message for v in outcome.violations)
