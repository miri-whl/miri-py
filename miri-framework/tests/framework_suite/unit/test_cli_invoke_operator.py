"""The cli.invoke operator: rules judge the live subject, loudly.

The cli family is behavioural — a rule supplies argv and expectations,
the configured subject answers. Wired by miri.yaml, the subject here is
miri-py's own CLI, so these tests run the real contract end to end:
the shipped rules must pass, a planted wrong expectation must FAIL
(the anti-vacuous obligation, executed), and rules the family lacks
report skipped with weight forfeited, never silently passed.
"""

from __future__ import annotations

import shutil
from collections import Counter
from pathlib import Path
from typing import Final

import pytest
import yaml

from miri_framework.artifact import NoArtifact
from miri_framework.config import current
from miri_framework.engine.families import CheckTarget, checks_for
from miri_framework.engine.findings import CheckOutcome, OutcomeStatus
from miri_framework.engine.rules import get_family_rules, load_rules
from miri_framework.engine.runner import run_family_checks

pytestmark = [pytest.mark.unit, pytest.mark.slow]

FAMILY = "cli"


#: How the changelog check words a release past the current version.
UNRELEASED: Final[str] = "newer than the current version"


def unreleased_only(outcome: CheckOutcome) -> bool:
    """Whether an outcome fails only on releases newer than the current version.

    Args:
        outcome: One check's outcome.

    Returns:
        True for a failure every violation of which is that one.
    """
    return (
        outcome.status is OutcomeStatus.FAILED
        and bool(outcome.violations)
        and all(UNRELEASED in violation.message for violation in outcome.violations)
    )


@pytest.fixture(scope="module")
def outcomes():
    """One full family run against the live CLI, shared."""
    get_family_rules.cache_clear()
    return run_family_checks(FAMILY)


class TestTheFamilyRuns:
    """Coverage is explicit; nothing passes silently."""

    def test_every_vendored_check_reports(self, outcomes) -> None:
        """43 checks in, 43 outcomes out."""
        assert len(outcomes) == len(checks_for(CheckTarget.CLI).ids())

    def test_covered_rules_pass_against_our_own_cli(self, outcomes) -> None:
        """The shipped rules hold on the subject that ships them.

        One failure is expected between releases: miri's change feed lists
        the release being written before the version is bumped to it, and
        the changelog check fails a release newer than the current version
        (decided by the owner on December 22). Only a failure whose every
        violation says that is let through, so the allowance ends when the
        version catches up with the feed.
        """
        executed = {
            o.check_id: o.status
            for o in outcomes
            if o.status is not OutcomeStatus.SKIPPED and not unreleased_only(o)
        }
        assert executed, "no rule executed - the family run is vacuous"
        failing = {i: s for i, s in executed.items() if s is not OutcomeStatus.PASSED}
        assert not failing, f"our own CLI fails its rules: {failing}"

    def test_uncovered_checks_forfeit(self, outcomes) -> None:
        """A check with no rule is skipped, its weight forfeited."""
        counts = Counter(o.status for o in outcomes)
        assert counts[OutcomeStatus.SKIPPED] == len(outcomes) - sum(
            1 for o in outcomes if o.status is not OutcomeStatus.SKIPPED
        )


class TestExpectationsJudge:
    """A wrong expectation fails; the operator measures, not blesses."""

    def test_a_planted_wrong_code_fails(self, tmp_path: Path) -> None:
        """Change one expected error code; the rule must FAIL."""
        rules_dir = current().family_config(FAMILY).rules_dir
        copy = tmp_path / "rules"
        shutil.copytree(rules_dir, copy)
        target = copy / "MIRI-CLI-013.yaml"
        document = yaml.safe_load(target.read_text())
        document["rule"]["expect"]["stdout_json"]["error.code"] = {
            "eq": "WRONG_CODE_PLANTED"
        }
        target.write_text(yaml.safe_dump(document, sort_keys=False))

        ids = frozenset(checks_for(CheckTarget.CLI).ids())
        rule_set = load_rules(rules_dir=copy, active_ids=ids)
        implementation = rule_set.implementation_for("MIRI-CLI-013")
        assert implementation is not None
        definition = checks_for(CheckTarget.CLI).get("MIRI-CLI-013")
        outcome = implementation(NoArtifact(), definition)
        assert outcome.status is OutcomeStatus.FAILED
        assert "WRONG_CODE_PLANTED" in outcome.violations[0].message

    def test_a_planted_forbidden_pattern_fails(self, tmp_path: Path) -> None:
        """stdout_not_matches that matches must fail the check."""
        rules_dir = current().family_config(FAMILY).rules_dir
        copy = tmp_path / "rules"
        shutil.copytree(rules_dir, copy)
        target = copy / "MIRI-CLI-008.yaml"
        document = yaml.safe_load(target.read_text())
        document["rule"]["expect"]["stdout_not_matches"] = ["schema_version"]
        target.write_text(yaml.safe_dump(document, sort_keys=False))

        ids = frozenset(checks_for(CheckTarget.CLI).ids())
        rule_set = load_rules(rules_dir=copy, active_ids=ids)
        implementation = rule_set.implementation_for("MIRI-CLI-008")
        definition = checks_for(CheckTarget.CLI).get("MIRI-CLI-008")
        outcome = implementation(NoArtifact(), definition)
        assert outcome.status is OutcomeStatus.FAILED
        assert "forbidden" in outcome.violations[0].message

    def test_a_planted_stderr_expectation_fails(self, tmp_path: Path) -> None:
        """stderr ops judge the diagnostic channel like stdout ops do."""
        rules_dir = current().family_config(FAMILY).rules_dir
        copy = tmp_path / "rules"
        shutil.copytree(rules_dir, copy)
        target = copy / "MIRI-CLI-005.yaml"
        document = yaml.safe_load(target.read_text())
        document["rule"]["expect"]["stderr_matches"] = ["NEVER_ON_STDERR_PLANTED"]
        target.write_text(yaml.safe_dump(document, sort_keys=False))

        ids = frozenset(checks_for(CheckTarget.CLI).ids())
        rule_set = load_rules(rules_dir=copy, active_ids=ids)
        implementation = rule_set.implementation_for("MIRI-CLI-005")
        definition = checks_for(CheckTarget.CLI).get("MIRI-CLI-005")
        outcome = implementation(NoArtifact(), definition)
        assert outcome.status is OutcomeStatus.FAILED
        assert "stderr does not match" in outcome.violations[0].message
