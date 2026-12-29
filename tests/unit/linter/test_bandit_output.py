"""What `analyze-code` reads out of bandit's JSON report.

bandit writes its severities in capitals and adds more keys to a finding
than are read here. The severity is a closed vocabulary, so one bandit
invents is counted as undefined and not dropped.
"""

from __future__ import annotations

import json

import pytest

from miri_py.features.analyze.engine.bandit import (
    BanditIssue,
    BanditOutput,
    BanditSeverity,
)

pytestmark = pytest.mark.unit

FINDING = {
    "filename": "/tmp/pkg/module.py",
    "line_number": 12,
    "test_name": "try_except_pass",
    "issue_severity": "LOW",
    "issue_text": "Try, Except, Pass detected.",
}


def _report(*severities: str) -> BanditOutput:
    """bandit's report naming the given severities, parsed.

    Args:
        *severities: The severity of each finding, as bandit writes it.

    Returns:
        The parsed report.
    """
    findings = [{**FINDING, "issue_severity": severity} for severity in severities]
    return BanditOutput.model_validate_json(json.dumps({"results": findings}))


class TestOneFinding:
    """A raw report entry parses itself."""

    def test_bandits_extra_fields_are_ignored(self) -> None:
        """bandit reports more than is read."""
        issue = BanditIssue.model_validate({**FINDING, "col_offset": 4})

        assert issue.test_name == "try_except_pass"
        assert issue.line_number == 12

    def test_severity_is_the_closed_vocabulary(self) -> None:
        """A member, not a lowercased string."""
        issue = BanditIssue.model_validate(FINDING)

        assert issue.issue_severity is BanditSeverity.LOW

    @pytest.mark.parametrize("raw", ["", "cosmic", None])
    def test_an_unknown_severity_is_undefined(self, raw: str | None) -> None:
        """Whatever bandit writes, the finding still parses.

        Args:
            raw: A severity outside bandit's vocabulary.
        """
        issue = BanditIssue.model_validate({**FINDING, "issue_severity": raw})

        assert issue.issue_severity is BanditSeverity.UNDEFINED


class TestTheCounts:
    """Each finding lands in one tally, whatever its casing."""

    @pytest.mark.parametrize("severity", list(BanditSeverity))
    def test_each_severity_counts(self, severity: BanditSeverity) -> None:
        """Every declared severity has its own tally.

        Args:
            severity: The severity the one finding carries.
        """
        report = _report(severity.value)

        assert report.count(severity) == 1
        assert report.severity_counts() == {severity: 1}

    def test_severity_is_case_insensitive(self) -> None:
        """bandit writes HIGH."""
        report = _report("HIGH", "Medium")

        assert report.count(BanditSeverity.HIGH) == 1
        assert report.count(BanditSeverity.MEDIUM) == 1

    def test_an_unknown_severity_is_counted_as_undefined(self) -> None:
        """It is counted where the vocabulary says it belongs."""
        assert _report("cosmic").severity_counts() == {BanditSeverity.UNDEFINED: 1}
