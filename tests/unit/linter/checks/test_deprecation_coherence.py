"""Unit tests for category E static checks (deprecation coherence)."""

import json
from pathlib import Path

import pytest
from pydantic import JsonValue

from miri_framework.engine.findings import SkipReason
from miri_py.features.score.engine import CheckRegistry, OutcomeStatus
from miri_py.features.score.engine.context import WheelContext
from miri_py.features.score.engine.implementations.deprecation import (
    check_replacements_resolve,
)
from tests.unit.linter.checks.test_identity_security import (
    LIFECYCLE_MEMBER,
    VALID_LIFECYCLE,
    lifecycle_wheel,
)
from tests.unit.linter.checks.test_implementations import (
    VALID_MANIFEST,
    build_wheel,
    definition_of,
    outcome_map,
)

DEPRECATED_SOURCE = '''"""API module."""
from typing_extensions import deprecated


@deprecated("Use new_api instead; removed in 2.0")
def old_api():
    """Old."""


def new_api():
    """New."""
'''

VALID_GUIDE = {
    "from_version": "1.1.0",
    "to_version": "1.2.0",
    "migration_type": "minor",
    "generated_at": "2026-08-18T12:00:00Z",
    "summary": {"breaking_changes": 0, "new_features": 0, "deprecations": 1},
    "deprecations": [
        {
            "id": "deprecation_old_api",
            "deprecated": "example_pkg.api.old_api",
            "replacement": "new_api",
            "removal_version": "2.0",
            "migration": "Use new_api instead; removed in 2.0",
        }
    ],
}

# `greet` and `old_api` are here because MIRI-PY-036 reads api_index in
# both directions since 0.8.0: `greet` is defined in the fixture's
# `__init__.py` and `old_api` beside `new_api` in `api.py`, so an index
# naming only the replacement describes less than the wheel exposes.
# The deprecated entry stays in the index on purpose — a name being
# deprecated is a fact about it, not grounds for dropping it from the
# routing map, and MIRI-PY-031 resolves the guide's `old_api` through
# this very index.
MANIFEST_WITH_API = dict(
    VALID_MANIFEST,
    api_index={
        "greet": {"type": "function", "purpose": "Greet someone by name."},
        "old_api": {"type": "function", "purpose": "Superseded by new_api"},
        "new_api": {"type": "function", "purpose": "Replacement API"},
    },
)

COHERENT_OVERRIDES = {
    "example_pkg/api.py": DEPRECATED_SOURCE,
    "example_pkg/agent-metadata/migration-guide.json": json.dumps(VALID_GUIDE),
    "example_pkg/agent-metadata/sdk-manifest.json": json.dumps(MANIFEST_WITH_API),
    LIFECYCLE_MEMBER: json.dumps(VALID_LIFECYCLE),
}

E_STATIC_CHECKS = [
    "MIRI-PY-028",
    "MIRI-PY-029",
    "MIRI-PY-031",
    "MIRI-PY-032",
    "MIRI-PY-033",
]


def coherent_wheel(tmp_path: Path, extra=None) -> Path:
    """A wheel whose markers, guide, and manifest agree."""
    overrides = dict(COHERENT_OVERRIDES)
    if extra:
        overrides.update(extra)
    return build_wheel(tmp_path, overrides)


@pytest.fixture(scope="module")
def registry() -> CheckRegistry:
    """Load the vendored registry once per module."""
    return CheckRegistry.load()


@pytest.mark.unit
class TestCoherentDeprecations:
    """When markers, inventory, and manifest agree, all E-statics pass."""

    def test_all_static_e_checks_pass(self, tmp_path: Path, registry: CheckRegistry):
        """028/029/031/032/033 pass on the coherent fixture."""
        outcomes = outcome_map(coherent_wheel(tmp_path), registry)
        for check_id in E_STATIC_CHECKS:
            assert outcomes[check_id].status is OutcomeStatus.PASSED, check_id

    def test_a_deprecation_that_is_not_an_object_is_left_out(
        self, tmp_path: Path, registry: CheckRegistry
    ):
        """The regression: `"deprecations": [3, ...]` stopped the whole run.

        Each check called `.get` on the entry, so `miri score` raised
        `AttributeError` before any outcome was reported. The entry names
        nothing, so it is left out; the schema rung of MIRI-PY-009 is what
        reports it.
        """
        guide = dict(VALID_GUIDE, deprecations=[3, *VALID_GUIDE["deprecations"]])
        wheel = coherent_wheel(
            tmp_path,
            {"example_pkg/agent-metadata/migration-guide.json": json.dumps(guide)},
        )

        outcomes = outcome_map(wheel, registry)

        for check_id in E_STATIC_CHECKS:
            assert outcomes[check_id].status is OutcomeStatus.PASSED, check_id

    def test_no_deprecations_is_not_applicable_rather_than_a_pass(
        self, tmp_path: Path, registry: CheckRegistry
    ):
        """A check that examined nothing must not report a pass.

        The standard marks these four conditional, and the checklist
        awards a not-applicable skip full weight — so this changes what
        the report says, not what it scores. It used to report `pass`,
        which is why every wheel with no deprecations collected the same
        13 points in this section and read as though its markers had
        been inspected.
        """
        outcomes = outcome_map(lifecycle_wheel(tmp_path), registry)
        for check_id in ["MIRI-PY-028", "MIRI-PY-029", "MIRI-PY-031", "MIRI-PY-032"]:
            outcome = outcomes[check_id]
            assert outcome.status is OutcomeStatus.SKIPPED, check_id
            assert outcome.skip_reason is SkipReason.CONDITION_NOT_APPLICABLE, check_id
            # Full weight either way: the score does not move.
            assert outcome.counts_full_weight, check_id


@pytest.mark.unit
class TestMarkerInventoryCoherence:
    """028/029: markers and inventory must derive from each other."""

    def test_listed_without_marker_fails_028(
        self, tmp_path: Path, registry: CheckRegistry
    ):
        """An inventory entry with no @deprecated in source fails 028."""
        wheel = coherent_wheel(
            tmp_path, {"example_pkg/api.py": "def old_api():\n    pass\n"}
        )
        outcome = outcome_map(wheel, registry)["MIRI-PY-028"]
        assert outcome.status is OutcomeStatus.FAILED
        assert "carries no" in outcome.violations[0].message

    def test_incomplete_marker_message_fails_028(
        self, tmp_path: Path, registry: CheckRegistry
    ):
        """A marker whose message names no replacement/removal fails 028."""
        source = DEPRECATED_SOURCE.replace(
            '"Use new_api instead; removed in 2.0"', '"Deprecated."'
        )
        wheel = coherent_wheel(tmp_path, {"example_pkg/api.py": source})
        outcome = outcome_map(wheel, registry)["MIRI-PY-028"]
        assert outcome.status is OutcomeStatus.FAILED
        assert "no replacement" in outcome.violations[0].message

    def test_marker_missing_from_inventory_fails_029(
        self, tmp_path: Path, registry: CheckRegistry
    ):
        """A marker absent from the guide's deprecations fails 029."""
        guide = dict(VALID_GUIDE, deprecations=[])
        wheel = coherent_wheel(
            tmp_path,
            {"example_pkg/agent-metadata/migration-guide.json": json.dumps(guide)},
        )
        outcome = outcome_map(wheel, registry)["MIRI-PY-029"]
        assert outcome.status is OutcomeStatus.FAILED
        assert "old_api" in outcome.violations[0].message


@pytest.mark.unit
class TestReplacementAndRemoval:
    """031/032: replacements resolve; removal versions are sane."""

    def test_unresolvable_replacement_fails_031(
        self, tmp_path: Path, registry: CheckRegistry
    ):
        """A replacement not in sdk-manifest's api_index fails 031."""
        guide = json.loads(json.dumps(VALID_GUIDE))
        guide["deprecations"][0]["replacement"] = "vanished_api"
        wheel = coherent_wheel(
            tmp_path,
            {"example_pkg/agent-metadata/migration-guide.json": json.dumps(guide)},
        )
        outcome = outcome_map(wheel, registry)["MIRI-PY-031"]
        assert outcome.status is OutcomeStatus.FAILED
        assert "vanished_api" in outcome.violations[0].message

    @pytest.mark.parametrize(
        ("index", "resolves"),
        [
            ({"pkg": {"members": {"new_api": 1}}}, True),
            ([{"deep": [{"name": "new_api"}]}], True),
            ({"pkg": {"purpose": "new_api"}}, False),
            ({"pkg": {"name": ["new_api"]}}, False),
            ("new_api", False),
        ],
    )
    def test_a_replacement_resolves_at_any_depth(
        self,
        tmp_path: Path,
        index: JsonValue,
        resolves: bool,
    ):
        """031 knows every key of the index, and every `name` inside it.

        Args:
            tmp_path: Where the wheel is built.
            index: The manifest's `api_index`, whatever its shape.
            resolves: Whether it names the guide's replacement.
        """
        manifest = dict(VALID_MANIFEST, api_index=index)
        member = "example_pkg/agent-metadata/sdk-manifest.json"
        wheel = coherent_wheel(tmp_path, {member: json.dumps(manifest)})

        outcome = check_replacements_resolve(
            WheelContext(wheel), definition_of(check_replacements_resolve)
        )

        assert outcome.is_passed() is resolves

    def test_past_removal_version_fails_032(
        self, tmp_path: Path, registry: CheckRegistry
    ):
        """A removal_version at or below the current release fails 032."""
        guide = json.loads(json.dumps(VALID_GUIDE))
        guide["deprecations"][0]["removal_version"] = "1.0.0"
        wheel = coherent_wheel(
            tmp_path,
            {"example_pkg/agent-metadata/migration-guide.json": json.dumps(guide)},
        )
        outcome = outcome_map(wheel, registry)["MIRI-PY-032"]
        assert outcome.status is OutcomeStatus.FAILED
        assert "not greater than" in outcome.violations[0].message


@pytest.mark.unit
class TestSupportStatus:
    """033: support.status coherence."""

    def test_deprecated_without_replacement_fails(
        self, tmp_path: Path, registry: CheckRegistry
    ):
        """deprecated/eol status without a successor purl fails 033."""
        lifecycle = json.loads(json.dumps(VALID_LIFECYCLE))
        lifecycle["support"]["status"] = "deprecated"
        wheel = coherent_wheel(tmp_path, {LIFECYCLE_MEMBER: json.dumps(lifecycle)})
        outcome = outcome_map(wheel, registry)["MIRI-PY-033"]
        assert outcome.status is OutcomeStatus.FAILED
        assert "replacement" in outcome.violations[0].message

    def test_deprecated_with_replacement_passes(
        self, tmp_path: Path, registry: CheckRegistry
    ):
        """A deprecated package naming its successor passes 033."""
        lifecycle = json.loads(json.dumps(VALID_LIFECYCLE))
        lifecycle["support"]["status"] = "deprecated"
        lifecycle["support"]["replacement"] = "pkg:pypi/example-pkg-ng@1.0.0"
        wheel = coherent_wheel(tmp_path, {LIFECYCLE_MEMBER: json.dumps(lifecycle)})
        assert (
            outcome_map(wheel, registry)["MIRI-PY-033"].status is OutcomeStatus.PASSED
        )
