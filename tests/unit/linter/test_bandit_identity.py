"""One `BanditIssue`, not two.

There were two classes of that name — `models/layers.py` and
`analyzers/findings/documents.py` — and both were live on a single call
path: `security_analyzer` produced the second, `SecurityAssessment`
declared the first, and pydantic compares by class identity. An empty
findings list validated, so it never showed on a machine without bandit
installed; the first real finding raised

    Input should be a valid dictionary or instance of BanditIssue
    [input_value=BanditIssue(...)]

about an instance of BanditIssue. `miri lint` crashed wherever bandit was
installed and reported something, and CI is such a machine.

`BanditSeverity` had the same duplication one layer down, and mypy found
it as soon as the first was merged: `security_analyzer` compared one
enum against the other, which is always False, so the severity counters
would have silently counted nothing.
"""

import pytest

from miri_py.features.analyze.engine.bandit import BanditIssue, BanditSeverity
from miri_py.linter.analyzers import findings as findings_package
from miri_py.linter.analyzers.findings import documents as findings_documents
from miri_py.linter.analyzers.security_analyzer import (
    BanditSeverity as AnalyzerSeverity,
)
from miri_py.linter.models import layers
from miri_py.linter.models.layers import SecurityAssessment

# Exactly what CI reported, from bandit's own JSON.
CI_FINDING = {
    "filename": "/tmp/pkg/module.py",
    "line_number": 12,
    "test_name": "try_except_pass",
    "issue_severity": "LOW",
    "issue_text": "Try, Except, Pass detected.",
}


@pytest.mark.unit
class TestOneClass:
    """Every path names the same class object."""

    def test_the_analyzer_and_the_report_share_a_bandit_issue(self):
        """Two classes of one name is two classes."""
        assert findings_package.BanditIssue is BanditIssue
        assert findings_documents.BanditIssue is BanditIssue
        assert layers.BanditIssue is BanditIssue

    def test_the_severity_enums_are_one(self):
        """`issue.issue_severity == member` across two enums is never true."""
        assert AnalyzerSeverity is BanditSeverity


@pytest.mark.unit
class TestTheCrash:
    """The payload that brought CI down."""

    def test_a_real_finding_reaches_the_assessment(self):
        """This raised a ValidationError naming the type it was given."""
        issue = findings_package.BanditIssue.model_validate(CI_FINDING)
        assessment = SecurityAssessment(bandit_issues=[issue])
        assert assessment.bandit_issues == [issue]

    def test_an_empty_list_was_never_the_test(self):
        """Why it passed everywhere bandit was absent."""
        assert SecurityAssessment(bandit_issues=[]).bandit_issues == []


@pytest.mark.unit
class TestSurvivingBehaviour:
    """The merged class keeps what each side needed."""

    def test_bandits_extra_fields_are_ignored(self):
        """From the parse model: bandit reports more than is read."""
        issue = BanditIssue.model_validate({**CI_FINDING, "col_offset": 4})
        assert issue.test_name == "try_except_pass"

    def test_severity_is_the_closed_vocabulary(self):
        """From the report model: a member, not a lowercased string."""
        assert BanditIssue.model_validate(CI_FINDING).issue_severity is (
            BanditSeverity.LOW
        )

    def test_an_unknown_severity_is_counted_as_undefined(self):
        """The parse model left it as a string matching no bucket, so a
        severity bandit invents would have been counted nowhere."""
        issue = BanditIssue.model_validate({**CI_FINDING, "issue_severity": "cosmic"})
        assert issue.issue_severity is BanditSeverity.UNDEFINED
