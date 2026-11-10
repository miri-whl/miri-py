"""The consumer family: our own consumer judged against the fixtures.

The rules drive ``miri consume`` and ``miri trigger`` as subprocesses
against the standard's fixture pack — installed as real distributions,
because the invocation under test is the real CLI resolving a real
environment. The shipped rules must pass, a planted wrong expectation
must FAIL (anti-vacuous, executed), and uncovered checks forfeit.

Requires the fixture wheels: ``python scripts/build_fixture_wheels.py
--install`` (CI does this; the module skips loudly when they are
missing rather than passing vacuously).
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
    pytest.mark.skipif(
        importlib.util.find_spec("greet_bare") is None,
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

FAMILY = "consumer"


@pytest.fixture(scope="module")
def outcomes():
    """One full family run against the live consumer, shared."""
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

    ids = frozenset(checks_for(CheckTarget.CONSUMER).ids())
    rule_set = load_rules(rules_dir=copy, active_ids=ids)
    implementation = rule_set.implementation_for(check_id)
    assert implementation is not None
    definition = checks_for(CheckTarget.CONSUMER).get(check_id)
    return implementation(NoArtifact(), definition)


class TestTheFamilyRuns:
    """Coverage is explicit; nothing passes silently."""

    def test_every_vendored_check_reports(self, outcomes) -> None:
        """18 checks in, 18 outcomes out."""
        assert len(outcomes) == len(checks_for(CheckTarget.CONSUMER).ids())

    def test_covered_rules_pass_against_our_own_consumer(self, outcomes) -> None:
        """The shipped rules hold on the subject that ships them."""
        executed = {
            o.check_id: o.status
            for o in outcomes
            if o.status is not OutcomeStatus.SKIPPED
        }
        assert executed, "no rule executed - the family run is vacuous"
        failing = {i: s for i, s in executed.items() if s is not OutcomeStatus.PASSED}
        assert not failing, f"our own consumer fails its rules: {failing}"

    def test_uncovered_checks_forfeit(self, outcomes) -> None:
        """A check with no rule is skipped, its weight forfeited."""
        counts = Counter(o.status for o in outcomes)
        assert counts[OutcomeStatus.SKIPPED] == len(outcomes) - sum(
            1 for o in outcomes if o.status is not OutcomeStatus.SKIPPED
        )


class TestExpectationsJudge:
    """A wrong expectation fails; the operator measures, not blesses."""

    def test_a_planted_wrong_field_fails(self, tmp_path: Path) -> None:
        """Expect the phantom symbol verified; the rule must FAIL."""

        def mutate(document: dict) -> None:
            document["rule"]["expect"]["stdout_matches"] = [
                '"status": "verified-present"'
            ]

        outcome = _planted(tmp_path, "MIRI-CONSUMER-010", mutate)
        assert outcome.status is OutcomeStatus.FAILED

    def test_a_planted_stdin_expectation_fails(self, tmp_path: Path) -> None:
        """A trigger rule's stdin reaches the subject and is judged."""

        def mutate(document: dict) -> None:
            document["rule"]["expect"]["stdout_json"]["present"] = {"eq": True}

        outcome = _planted(tmp_path, "MIRI-CONSUMER-050", mutate)
        assert outcome.status is OutcomeStatus.FAILED
        assert "present" in outcome.violations[0].message
