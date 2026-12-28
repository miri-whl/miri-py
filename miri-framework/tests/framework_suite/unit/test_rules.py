"""The rule loader refuses what would fail silently, and fixtures run.

Rules absorbed `bindings.yaml` in Stage B: every check's verification is
now a YAML file naming an operator. Two things need proving. First, the
loader's refusals — an unknown operator, an argument the vocabulary does
not declare, a restated definition-owned field, an unknown check id, a
missing schema, a stale native binding — each planted here and required
to raise `RuleError` by name, because the archived engine's swallowed
lookup left 13 of 16 rules silently unreachable. Second, the fixtures:
a declarative rule is a new execution path, so each of the four ships
`proof.fixtures` and this file MATERIALISES them and runs the compiled
rule — a passing fixture must pass, a failing fixture must FAIL, which
is the anti-vacuous-pass obligation rule-v1 enforces structurally.
"""

from __future__ import annotations

import json
import shutil
from datetime import date
from pathlib import Path

import pytest
import yaml

from framework_suite.support import (
    LIFECYCLE_MEMBER,
    VALID_LIFECYCLE,
    WheelContext,
    build_wheel,
)
from miri_framework.engine import CheckRegistry, OutcomeStatus, get_registry
from miri_framework.engine.rules import (
    OPERATOR_NATIVE,
    RuleError,
    RuleSet,
    get_rules,
    load_rules,
)

pytestmark = pytest.mark.unit

from miri_framework.config import current

RULES_DIR = current().rules_dir

#: How each named fixture is materialised: build_wheel overrides.
#: A None value removes the member entirely.
FIXTURE_OVERRIDES: dict[str, dict[str, str | None]] = {
    "conforming-wheel": {},
    "lifecycle-valid": {LIFECYCLE_MEMBER: json.dumps(VALID_LIFECYCLE)},
    "sdk-manifest-absent": {"example_pkg/agent-metadata/sdk-manifest.json": None},
    "sdk-manifest-invalid": {
        "example_pkg/agent-metadata/sdk-manifest.json": json.dumps(
            {"miri_version": "not-a-version"}
        )
    },
    "usage-patterns-absent": {"example_pkg/agent-metadata/usage-patterns.json": None},
    "usage-patterns-invalid": {
        "example_pkg/agent-metadata/usage-patterns.json": json.dumps(
            {"patterns": "not-a-list"}
        )
    },
    "api-graph-absent": {},  # the base fixture ships no api-graph.json
    "api-graph-invalid": {
        "example_pkg/agent-metadata/api-graph.json": json.dumps({"nodes": "not-a-list"})
    },
    "lifecycle-absent": {"example_pkg/agent-metadata/lifecycle.json": None},
    "lifecycle-invalid": {
        "example_pkg/agent-metadata/lifecycle.json": json.dumps(
            {"identity": {"purl": 5}}
        )
    },
}


@pytest.fixture(scope="module")
def registry() -> CheckRegistry:
    """The vendored registry."""
    return get_registry()


@pytest.fixture(scope="module")
def rule_set() -> RuleSet:
    """The shipped rules, loaded once."""
    return get_rules()


def _declarative_cases() -> list[tuple[str, str, bool]]:
    """(check id, fixture name, expected pass) for every declared proof."""
    cases = []
    for path in sorted(RULES_DIR.glob("*.yaml")):
        document = yaml.safe_load(path.read_text())
        fixtures = document.get("proof", {}).get("fixtures")
        if not fixtures:
            continue
        for name in fixtures["passes"]:
            cases.append((document["check"], name, True))
        for name in fixtures["fails"]:
            cases.append((document["check"], name, False))
    return cases


class TestTheShippedRulesLoad:
    """40 rules, every binding resolving, every proof materialisable."""

    def test_every_active_check_has_a_rule(
        self, registry: CheckRegistry, rule_set: RuleSet
    ) -> None:
        """A check with no rule skips with forfeited weight — none do."""
        active = {definition.id for definition in registry.active()}
        assert set(rule_set.rules) == active

    def test_every_named_fixture_has_a_builder(self) -> None:
        """A proof naming an unknown fixture would test nothing."""
        named = {name for _, name, _ in _declarative_cases()}
        missing = sorted(named - set(FIXTURE_OVERRIDES))
        assert not missing, f"no builder for fixtures: {missing}"

    def test_get_rules_is_cached(self) -> None:
        """One load per process; the loader is not free."""
        assert get_rules() is get_rules()


class TestDeclarativeFixturesExecute:
    """Each declared proof runs; failing fixtures must actually fail."""

    @pytest.mark.parametrize(
        ("check_id", "fixture_name", "expected_pass"),
        _declarative_cases(),
        ids=[f"{c}-{n}" for c, n, _ in _declarative_cases()],
    )
    def test_fixture_outcome(
        self,
        check_id: str,
        fixture_name: str,
        expected_pass: bool,
        tmp_path: Path,
        registry: CheckRegistry,
        rule_set: RuleSet,
    ) -> None:
        """The compiled rule reaches the declared verdict on the fixture."""
        wheel = build_wheel(tmp_path, FIXTURE_OVERRIDES[fixture_name])
        implementation = rule_set.implementation_for(check_id)
        assert implementation is not None
        outcome = implementation(WheelContext(wheel), registry.get(check_id))
        expected = OutcomeStatus.PASSED if expected_pass else OutcomeStatus.FAILED
        assert outcome.status is expected, (
            f"{check_id} on fixture {fixture_name!r}: expected "
            f"{expected.name}, got {outcome.status.name} - a failing "
            "fixture that passes is the vacuous-pass class"
        )

    def test_the_parametrisation_is_not_vacuous(self) -> None:
        """Four declarative rules, each with at least one failing case."""
        cases = _declarative_cases()
        failing_by_check: dict[str, int] = {}
        for check_id, _, expected_pass in cases:
            if not expected_pass:
                failing_by_check[check_id] = failing_by_check.get(check_id, 0) + 1
        # 4 -> 3 at 0.6.0: MIRI-PY-007 became a tiered NATIVE (its truth
        # rungs are code). 3 -> 2 at 0.7.4: MIRI-PY-010 was withdrawn
        # upstream and its rule retired, so two document.schema_valid
        # rules carry failing fixtures.
        assert len(failing_by_check) == 2
        assert all(count >= 1 for count in failing_by_check.values())


@pytest.fixture
def rules_copy(tmp_path: Path) -> Path:
    """A mutable copy of the shipped rules, for planting defects."""
    target = tmp_path / "rules"
    shutil.copytree(RULES_DIR, target)
    return target


def _rewrite_rule(directory: Path, check_id: str, mutate) -> None:
    """Apply a mutation to one rule file's parsed mapping."""
    path = directory / f"{check_id}.yaml"
    document = yaml.safe_load(path.read_text())
    mutate(document)
    path.write_text(yaml.safe_dump(document, sort_keys=False))


def _some_native_id(rule_set: RuleSet) -> str:
    """Any native rule's check id."""
    return sorted(
        rule.check_id
        for rule in rule_set.rules.values()
        if rule.operator == OPERATOR_NATIVE
    )[0]


def _some_declarative_id(rule_set: RuleSet) -> str:
    """Any declarative rule's check id."""
    return sorted(
        rule.check_id
        for rule in rule_set.rules.values()
        if rule.operator != OPERATOR_NATIVE
    )[0]


class TestRefusals:
    """Each planted defect aborts the load by name, never skips a check."""

    def test_an_unknown_operator_is_refused(
        self, registry: CheckRegistry, rule_set: RuleSet, rules_copy: Path
    ) -> None:
        """An operator outside the vocabulary must abort, not skip.

        Planted on a declarative rule: planting it on a native one is
        refused earlier by rule-v1 itself, which requires proof of any
        non-native rule before the vocabulary is even consulted.
        """
        check_id = _some_declarative_id(rule_set)

        def mutate(document: dict) -> None:
            document["rule"] = {"operator": "quantum.entangle"}

        _rewrite_rule(rules_copy, check_id, mutate)
        with pytest.raises(RuleError, match="quantum.entangle"):
            load_rules(registry, rules_copy)

    def test_a_restated_weight_is_refused(
        self, registry: CheckRegistry, rule_set: RuleSet, rules_copy: Path
    ) -> None:
        """The authority model: worth is the definition's, never a rule's."""
        check_id = _some_native_id(rule_set)

        def mutate(document: dict) -> None:
            document["weight"] = 99

        _rewrite_rule(rules_copy, check_id, mutate)
        with pytest.raises(RuleError, match="weight"):
            load_rules(registry, rules_copy)

    def test_an_undeclared_argument_is_refused(
        self, registry: CheckRegistry, rule_set: RuleSet, rules_copy: Path
    ) -> None:
        """An argument the operator does not declare is a typo, loudly."""
        check_id = _some_declarative_id(rule_set)

        def mutate(document: dict) -> None:
            document["rule"]["shcema"] = "sdk-manifest-v1.json"

        _rewrite_rule(rules_copy, check_id, mutate)
        with pytest.raises(RuleError, match="shcema"):
            load_rules(registry, rules_copy)

    def test_an_unknown_check_id_is_refused(
        self, registry: CheckRegistry, rules_copy: Path
    ) -> None:
        """The SEC-002 class, at the rule layer."""
        planted = "MIRI-PY-999"  # id-audit: deliberate-unknown
        source = rules_copy / f"{planted}.yaml"
        source.write_text(
            yaml.safe_dump(
                {
                    "check": planted,
                    "rule": {
                        "operator": "native",
                        "binding": "miri_framework.engine.rules:get_rules",
                    },
                },
                sort_keys=False,
            )
        )
        with pytest.raises(RuleError, match=planted):
            load_rules(registry, rules_copy)

    def test_a_stale_native_binding_is_refused(
        self, registry: CheckRegistry, rule_set: RuleSet, rules_copy: Path
    ) -> None:
        """A renamed function must fail the load, not skip the check."""
        check_id = _some_native_id(rule_set)

        def mutate(document: dict) -> None:
            document["rule"]["binding"] = (
                "miri_py.features.score.engine.implementations:check_renamed_away"
            )

        _rewrite_rule(rules_copy, check_id, mutate)
        with pytest.raises(RuleError, match="check_renamed_away"):
            load_rules(registry, rules_copy)

    def test_an_unshipped_schema_is_refused(
        self, registry: CheckRegistry, rule_set: RuleSet, rules_copy: Path
    ) -> None:
        """A schema the package does not ship could never run."""
        check_id = _some_declarative_id(rule_set)

        def mutate(document: dict) -> None:
            document["rule"]["schema"] = "no-such-schema-v9.json"

        _rewrite_rule(rules_copy, check_id, mutate)
        with pytest.raises(RuleError, match="no-such-schema-v9"):
            load_rules(registry, rules_copy)

    def test_a_declarative_rule_without_proof_is_refused(
        self, registry: CheckRegistry, rule_set: RuleSet, rules_copy: Path
    ) -> None:
        """A rule nobody has proven can fail is the vacuous-pass class."""
        check_id = _some_declarative_id(rule_set)

        def mutate(document: dict) -> None:
            document.pop("proof")

        _rewrite_rule(rules_copy, check_id, mutate)
        with pytest.raises(RuleError, match="proof"):
            load_rules(registry, rules_copy)

    def test_a_value_json_cannot_write_is_refused(
        self, registry: CheckRegistry, rule_set: RuleSet, rules_copy: Path
    ) -> None:
        """YAML's unquoted date is no JSON value, so nothing equals it.

        Args:
            registry: The vendored registry.
            rule_set: The shipped rules.
            rules_copy: The rules to plant the date in.
        """
        check_id = _some_declarative_id(rule_set)
        path = rules_copy / f"{check_id}.yaml"
        document = yaml.safe_load(path.read_text())
        document["rule"] = {
            "operator": "mcp.invoke",
            "expect": {"envelope_json": {"released": {"eq": date(2026, 1, 1)}}},
        }
        path.write_text(yaml.safe_dump(document, sort_keys=False))
        with pytest.raises(RuleError, match=check_id):
            load_rules(registry, rules_copy)

    def test_a_misnamed_file_is_refused(
        self, registry: CheckRegistry, rule_set: RuleSet, rules_copy: Path
    ) -> None:
        """The filename and the declared check must be the same fact."""
        check_id = _some_native_id(rule_set)
        source = rules_copy / f"{check_id}.yaml"
        source.rename(rules_copy / "MIRI-PY-098.yaml")  # id-audit: deliberate-unknown
        with pytest.raises(RuleError, match="lying"):
            load_rules(registry, rules_copy)
