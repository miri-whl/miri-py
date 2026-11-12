"""The mcp.invoke operator: the metadata surface judged on the wire.

The surface family is behavioural — a rule names a tool, arguments, and
expectations over the raw JSON-RPC response and the section-4 envelope
it carries; the configured subject (miri-py's own MCP server) answers.
The shipped rules must pass, a planted wrong expectation must FAIL on
either layer (the anti-vacuous obligation, executed), and checks the
family lacks report skipped with weight forfeited, never silently
passed.
"""

from __future__ import annotations

import importlib.util
import shutil
from collections import Counter
from pathlib import Path

import pytest
import yaml

from miri_framework.artifact import NoArtifact
from miri_framework.config import current
from miri_framework.engine.families import CheckTarget, checks_for
from miri_framework.engine.findings import OutcomeStatus
from miri_framework.engine.rules import get_family_rules, load_rules
from miri_framework.engine.runner import run_family_checks

pytestmark = [
    pytest.mark.unit,
    # MIRI-SURFACE-032 drives the greet-miri fixture wheel (the one
    # subject that always ships a manifest; miri_py's own metadata is
    # build-time generated and absent on a fresh checkout).
    pytest.mark.skipif(
        importlib.util.find_spec("greet_miri") is None,
        reason=(
            "consumption fixtures not installed - run "
            "scripts/build_fixture_wheels.py --install"
        ),
    ),
    # Spawns the CLI as a child process: integration work
    # that lived under `unit/`. The fast gate skips it; CI runs
    # the whole suite with no marker filter.
    pytest.mark.slow,
]

FAMILY = "surface"


@pytest.fixture(scope="module")
def outcomes():
    """One full family run against the live MCP surface, shared."""
    get_family_rules.cache_clear()
    return run_family_checks(FAMILY)


def _planted(tmp_path: Path, check_id: str, mutate) -> OutcomeStatus:
    """One rule with a planted expectation, executed.

    Args:
        tmp_path: The test's scratch directory.
        check_id: The rule to copy and corrupt.
        mutate: Callable applied to the parsed rule document.

    Returns:
        The outcome of running the corrupted rule live.
    """
    rules_dir = current().family_config(FAMILY).rules_dir
    copy = tmp_path / "rules"
    shutil.copytree(rules_dir, copy)
    target = copy / f"{check_id}.yaml"
    document = yaml.safe_load(target.read_text())
    mutate(document)
    target.write_text(yaml.safe_dump(document, sort_keys=False))

    ids = frozenset(checks_for(CheckTarget.SURFACE).ids())
    rule_set = load_rules(rules_dir=copy, active_ids=ids)
    implementation = rule_set.implementation_for(check_id)
    assert implementation is not None
    definition = checks_for(CheckTarget.SURFACE).get(check_id)
    return implementation(NoArtifact(), definition)


class TestTheFamilyRuns:
    """Coverage is explicit; nothing passes silently."""

    def test_every_vendored_check_reports(self, outcomes) -> None:
        """18 checks in, 18 outcomes out."""
        assert len(outcomes) == len(checks_for(CheckTarget.SURFACE).ids())

    def test_covered_rules_pass_against_our_own_surface(self, outcomes) -> None:
        """The shipped rules hold on the subject that ships them."""
        executed = {
            o.check_id: o.status
            for o in outcomes
            if o.status is not OutcomeStatus.SKIPPED
        }
        assert executed, "no rule executed - the family run is vacuous"
        failing = {i: s for i, s in executed.items() if s is not OutcomeStatus.PASSED}
        assert not failing, f"our own surface fails its rules: {failing}"

    def test_uncovered_checks_forfeit(self, outcomes) -> None:
        """A check with no rule is skipped, its weight forfeited."""
        counts = Counter(o.status for o in outcomes)
        assert counts[OutcomeStatus.SKIPPED] == len(outcomes) - sum(
            1 for o in outcomes if o.status is not OutcomeStatus.SKIPPED
        )


class TestExpectationsJudge:
    """A wrong expectation fails; the operator measures, not blesses."""

    def test_a_planted_wrong_envelope_code_fails(self, tmp_path: Path) -> None:
        """Change one expected error code; the rule must FAIL."""

        def mutate(document: dict) -> None:
            document["rule"]["expect"]["envelope_json"]["error.code"] = {
                "eq": "WRONG_CODE_PLANTED"
            }

        outcome = _planted(tmp_path, "MIRI-SURFACE-020", mutate)
        assert outcome.status is OutcomeStatus.FAILED
        assert "WRONG_CODE_PLANTED" in outcome.violations[0].message

    def test_a_planted_response_layer_expectation_fails(self, tmp_path: Path) -> None:
        """The raw JSON-RPC layer is judged independently."""

        def mutate(document: dict) -> None:
            document["rule"]["expect"]["response_json"] = {"error": {"exists": True}}

        outcome = _planted(tmp_path, "MIRI-SURFACE-051", mutate)
        assert outcome.status is OutcomeStatus.FAILED

    def test_an_envelope_expectation_on_a_bare_result_fails(
        self, tmp_path: Path
    ) -> None:
        """initialize carries no tool content; asking for one is loud."""

        def mutate(document: dict) -> None:
            document["rule"]["expect"]["envelope_json"] = {"ok": {"eq": True}}

        outcome = _planted(tmp_path, "MIRI-SURFACE-050", mutate)
        assert outcome.status is OutcomeStatus.FAILED
        assert "content" in outcome.violations[0].message
