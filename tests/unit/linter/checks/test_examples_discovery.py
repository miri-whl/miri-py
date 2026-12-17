"""Unit tests for category C/F static checks (examples, docs, templates, 011)."""

import json
from pathlib import Path

import pytest

from miri_framework.engine.models import Tier
from miri_py.features.score.engine import CheckRegistry, OutcomeStatus, SkipReason
from tests.unit.linter.checks.test_implementations import (
    DIST_INFO,
    build_wheel,
    outcome_map,
)

# A quickstart imports the package it ships in and shows it being used.
# This was `print("hello")` in a try/except — enough for MIRI-PY-014 when
# that check tested only that the file existed, and nothing a reader
# could learn the package from.
QUICKSTART = '''"""Quickstart."""
import example_pkg

try:
    print(example_pkg.__version__)
except ValueError:
    raise
'''

RICH_OVERRIDES = {
    "example_pkg/examples/quickstart.py": QUICKSTART,
    f"{DIST_INFO}/AGENT_EXAMPLES.json": json.dumps(
        {"examples": [{"file": "quickstart.py"}]}
    ),
    # Body content, not just a heading. These were "# API" and "# Help",
    # which MIRI-PY-037's third clause calls a stub — "headings with no
    # body content" — and which passed while that clause went
    # unimplemented.
    "example_pkg/docs/api_reference.md": (
        "# API\n\nexample_pkg exposes `greet(name)`, which returns a "
        "greeting string.\n"
    ),
    "example_pkg/docs/troubleshooting.md": (
        "# Help\n\nIf the import fails, check that the package is "
        "installed in the active environment.\n"
    ),
}


@pytest.fixture(scope="module")
def registry() -> CheckRegistry:
    """Load the vendored registry once per module."""
    return CheckRegistry.load()


@pytest.mark.unit
class TestConformingExamples:
    """A wheel with examples, index, and docs passes the static C/F checks."""

    def test_static_c_and_f_checks_pass(self, tmp_path: Path, registry: CheckRegistry):
        """011, 014, 017, 037, 039 pass; 038 skips (no templates).

        016 left the list at 0.6.0: withdrawn, its both-ways join now
        rides 014's T3 - which the same PASSED assertion covers.
        """
        outcomes = outcome_map(build_wheel(tmp_path, RICH_OVERRIDES), registry)
        for check_id in [
            "MIRI-PY-011",
            "MIRI-PY-014",
            "MIRI-PY-017",
            "MIRI-PY-037",
            "MIRI-PY-039",
        ]:
            assert outcomes[check_id].status is OutcomeStatus.PASSED, check_id
        assert (
            outcomes["MIRI-PY-038"].skip_reason is SkipReason.CONDITION_NOT_APPLICABLE
        )


@pytest.mark.unit
class TestExampleChecks:
    """014/016/017 failure paths."""

    def test_missing_quickstart_fails(self, tmp_path: Path, registry: CheckRegistry):
        """The base fixture has no examples directory at all."""
        outcomes = outcome_map(build_wheel(tmp_path), registry)
        assert outcomes["MIRI-PY-014"].status is OutcomeStatus.FAILED

    def test_index_mismatches_counted_both_directions(
        self, tmp_path: Path, registry: CheckRegistry
    ):
        """A ghost index entry and an unindexed file are separate violations."""
        overrides = dict(RICH_OVERRIDES)
        overrides[f"{DIST_INFO}/AGENT_EXAMPLES.json"] = json.dumps(
            {"examples": [{"file": "quickstart.py"}, {"file": "ghost.py"}]}
        )
        overrides["example_pkg/examples/advanced.py"] = "print('x')\n"
        outcomes = outcome_map(build_wheel(tmp_path, overrides), registry)
        # 016 withdrawn at 0.6.0: the both-ways join is 014's T3, so
        # the mismatch caps 014 at T1 - status stays PASSED (the
        # conformance tier held), the ladder says how far it got, and
        # the ghost/unindexed pair costs the T3 share of the weight.
        outcome = outcomes["MIRI-PY-014"]
        assert outcome.status is OutcomeStatus.PASSED
        assert outcome.tier_earned is Tier.T1
        assert outcome.earned_share < outcome.assessable_share

    def test_no_error_handling_fails_per_example(
        self, tmp_path: Path, registry: CheckRegistry
    ):
        """When no example handles errors, each lacking file is a violation."""
        overrides = dict(RICH_OVERRIDES)
        overrides["example_pkg/examples/quickstart.py"] = "print('hi')\n"
        overrides[f"{DIST_INFO}/AGENT_EXAMPLES.json"] = json.dumps(
            {"examples": [{"file": "quickstart.py"}]}
        )
        outcomes = outcome_map(build_wheel(tmp_path, overrides), registry)
        outcome = outcomes["MIRI-PY-017"]
        assert outcome.status is OutcomeStatus.FAILED
        assert len(outcome.violations) == 1


@pytest.mark.unit
class TestBuildWindow:
    """MIRI-PY-011: metadata generated after packaging is flagged."""

    def test_future_generated_at_fails(self, tmp_path: Path, registry: CheckRegistry):
        """A generated_at far beyond the archive timestamps is stale-edited."""
        from tests.unit.linter.checks.test_implementations import VALID_MANIFEST

        stale = dict(VALID_MANIFEST, generated_at="2199-01-01T00:00:00Z")
        wheel = build_wheel(
            tmp_path,
            {"example_pkg/agent-metadata/sdk-manifest.json": json.dumps(stale)},
        )
        outcome = outcome_map(wheel, registry)["MIRI-PY-011"]
        assert outcome.status is OutcomeStatus.FAILED
        assert "postdates packaging" in outcome.violations[0].message

    def test_unparsable_generated_at_fails(
        self, tmp_path: Path, registry: CheckRegistry
    ):
        """A non-ISO generated_at is a violation, not a crash."""
        from tests.unit.linter.checks.test_implementations import VALID_MANIFEST

        broken = dict(VALID_MANIFEST, generated_at="last tuesday")
        wheel = build_wheel(
            tmp_path,
            {"example_pkg/agent-metadata/sdk-manifest.json": json.dumps(broken)},
        )
        outcome = outcome_map(wheel, registry)["MIRI-PY-011"]
        assert outcome.status is OutcomeStatus.FAILED
        assert "ISO timestamp" in outcome.violations[0].message


@pytest.mark.unit
class TestDocsAndTemplates:
    """037/038 failure paths."""

    def test_docs_without_troubleshooting_fails(
        self, tmp_path: Path, registry: CheckRegistry
    ):
        """An api_reference alone does not satisfy 037."""
        overrides = dict(RICH_OVERRIDES)
        del overrides["example_pkg/docs/troubleshooting.md"]
        outcomes = outcome_map(build_wheel(tmp_path, overrides), registry)
        assert outcomes["MIRI-PY-037"].status is OutcomeStatus.FAILED

    def test_template_coherence_and_placeholders(
        self, tmp_path: Path, registry: CheckRegistry
    ):
        """Ghost entries, unindexed files, and missing placeholders all count."""
        overrides = dict(RICH_OVERRIDES)
        overrides[f"{DIST_INFO}/TEMPLATES.json"] = json.dumps(
            {"templates": [{"file": "ghost.py", "placeholders": ["name"]}]}
        )
        overrides["example_pkg/templates/basic.py"] = "# {placeholder}\n"
        outcomes = outcome_map(build_wheel(tmp_path, overrides), registry)
        outcome = outcomes["MIRI-PY-038"]
        assert outcome.status is OutcomeStatus.FAILED
        messages = " | ".join(v.message for v in outcome.violations)
        assert "ghost.py" in messages
        assert "basic.py" in messages


@pytest.mark.unit
class TestReproducibleBuilds:
    """011 must not false-positive on fixed-timestamp (reproducible) wheels."""

    def test_fixed_timestamps_pass_with_valid_generated_at(
        self, tmp_path: Path, registry: CheckRegistry
    ):
        """A SOURCE_DATE_EPOCH-style wheel with sane generated_at passes."""
        import zipfile

        source = build_wheel(tmp_path, RICH_OVERRIDES)
        fixed = tmp_path / "fixed.whl"
        with zipfile.ZipFile(source) as src, zipfile.ZipFile(fixed, "w") as dst:
            for member in src.namelist():
                info = zipfile.ZipInfo(member, date_time=(2020, 2, 2, 0, 0, 0))
                dst.writestr(info, src.read(member))
        outcomes = outcome_map(fixed, registry)
        assert outcomes["MIRI-PY-011"].status is OutcomeStatus.PASSED
