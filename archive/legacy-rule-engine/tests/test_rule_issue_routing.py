"""Rule-issue routing tests, archived with the engine they exercise.

These asserted that a `RuleCategory` reached exactly one validation
layer, through `MIRILinter._integrate_rule_issues` and
`linting/layer_routing.py`. Both went with the legacy rule engine — see
archive/README.md — so nothing they describe exists any more.

Kept next to the code rather than deleted: the routing table they check
is the only written record of which layer each rule category reported
under.
"""

from pathlib import Path

import pytest

from miri_py.linter.main import MIRILinter


class TestRuleIssueRouting:
    """One category, one layer."""

    def _integrate(self, linter: MIRILinter, wheel: Path, issue) -> dict:
        """Route one issue and return every layer result by name.

        Layers come from a real report rather than being constructed
        here: each result model has required fields of its own, and a
        hand-built stand-in drifts from the shape the routing actually
        receives. Their message lists are emptied first so what lands is
        unambiguous.

        Args:
            linter: The linter under test.
            wheel: A wheel to produce a real report from.
            issue: The ValidationIssue to route.

        Returns:
            Layer name to result object.
        """
        report = linter.validate_wheel(wheel)
        layers = {
            "standard_whl": report.standard_whl_result,
            "external_tools": report.external_tools_result,
            "miri_compliance": report.miri_compliance_result,
            "quality": report.quality_assessment_result,
            "best_practices": report.best_practices_result,
            "changelog": report.changelog_result,
        }
        for result in layers.values():
            result.errors.clear()
            result.warnings.clear()

        linter._integrate_rule_issues([issue], *layers.values())
        return layers

    @pytest.mark.parametrize(
        ("category", "expected_layer"),
        [
            ("metadata", "standard_whl"),
            ("wheel", "standard_whl"),
            ("files", "standard_whl"),
            ("pyproject", "standard_whl"),
            ("miri-metadata", "miri_compliance"),
            ("miri-api", "miri_compliance"),
            ("miri-patterns", "miri_compliance"),
            ("performance", "quality"),
            ("style", "quality"),
            ("typing", "quality"),
            ("docs", "quality"),
            ("testing", "quality"),
            ("security", "best_practices"),
        ],
    )
    def test_each_constructible_category_reaches_exactly_one_layer(
        self,
        linter: MIRILinter,
        sample_wheel_path: Path,
        category: str,
        expected_layer: str,
    ) -> None:
        """Every category a ValidationIssue can actually carry, routed.

        Replaces an unconditional `pytest.skip("Complex ValidationIssue
        test")`. The routing is an if/elif over category names, so an
        issue landing in two layers or none is invisible without this.
        """
        from miri_py.linter.rules.models import RuleSeverity, ValidationIssue

        issue = ValidationIssue(
            rule_code="X-001",
            rule_name="probe",
            category=category,
            severity=RuleSeverity.ERROR,
            message=f"probe issue for {category}",
        )

        layers = self._integrate(linter, sample_wheel_path, issue)
        landed = [name for name, result in layers.items() if result.errors]

        assert landed == [expected_layer]

    def test_two_routing_branches_cannot_be_reached_at_all(self) -> None:
        """The external-tools and changelog branches are dead code.

        `_integrate_rule_issues` routes on category names including
        `twine`, `pyroma`, `external_tools`, `changelog`, `versioning`
        and `maintenance` — none of which `RuleCategory` declares. The
        field is a strict enum with validate_assignment on, so no
        ValidationIssue can ever carry them, and rule issues therefore
        never reach two of the six layers that carry 25% of the base
        score between them.

        This is the reason the test that used to sit here was skipped as
        "Complex ValidationIssue test". Recorded as measured rather than
        fixed: repairing it means changing which categories exist and
        which layer they score against, which moves scores and belongs
        with the Phase 4.0 rule-engine work (see CLAUDE.md). The
        assertion is written so that fixing it fails this test.
        """
        from miri_py.linter.rules.models import RuleCategory

        declared = {member.value for member in RuleCategory}
        external_tools_branch = {
            "external_tools",
            "twine",
            "check_wheel_contents",
            "pydistcheck",
            "pyroma",
        }
        changelog_branch = {
            "changelog",
            "versioning",
            "miri_compatibility",
            "maintenance",
        }

        assert not (external_tools_branch & declared)
        assert not (changelog_branch & declared)

    def test_documentation_is_listed_under_two_branches(self) -> None:
        """`documentation` appears in the quality list and the changelog list.

        An if/elif takes the first match, so the changelog listing is
        unreachable even if the category became constructible. Both
        spellings are dead today — `documentation` is not a RuleCategory
        value; the value is `docs` — so this records the shadowing before
        anyone adds the category and expects the changelog branch to fire.
        """
        from miri_py.linter.rules.models import RuleCategory

        assert "documentation" not in {member.value for member in RuleCategory}
        assert RuleCategory.DOCUMENTATION.value == "docs"


