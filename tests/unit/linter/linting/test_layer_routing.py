"""Routing rule findings to layers.

The chain this replaced matched `category` against twenty-six string
literals while `Rule.category` is a thirteen-member `StrEnum`, so half
the table could never match and two layer branches were unreachable in
full. It also had no terminal `else`, so a category nobody routed would
have been dropped with no log line.

The invariant worth holding is the first test here: every member of the
enum routes somewhere. It is what makes adding a category without
deciding where its findings go a CI failure rather than silent loss.
"""

from __future__ import annotations

import logging

import pytest

from miri_py.linter.linting.layer_routing import (
    LAYER_FOR_CATEGORY,
    LAYERS_NOT_INVALIDATED_BY_ERRORS,
    ValidationLayer,
    invalidates_on_error,
    layer_for,
    unrouted_categories,
)
from miri_py.linter.rules.models import RuleCategory, ValidationIssue


class TestCoverage:
    """The table against the enum."""

    def test_every_category_routes(self) -> None:
        """No rule category is left without a layer."""
        assert unrouted_categories() == frozenset()

    def test_table_routes_only_real_categories(self) -> None:
        """Nothing in the table is a string that cannot occur.

        Thirteen of the twenty-six literals in the old chain were not
        members of RuleCategory.
        """
        assert set(LAYER_FOR_CATEGORY) <= set(RuleCategory)

    def test_every_target_is_a_layer(self) -> None:
        """Each route names a real layer."""
        assert set(LAYER_FOR_CATEGORY.values()) <= set(ValidationLayer)

    @pytest.mark.parametrize("category", list(RuleCategory))
    def test_layer_for_answers_for_every_member(self, category: RuleCategory) -> None:
        """Lookup succeeds for anything the type system permits."""
        assert layer_for(category) is not None


class TestRoutes:
    """The routes themselves, as the chain had them."""

    @pytest.mark.parametrize(
        ("category", "layer"),
        [
            (RuleCategory.METADATA, ValidationLayer.STANDARD_WHL),
            (RuleCategory.WHEEL_STRUCTURE, ValidationLayer.STANDARD_WHL),
            (RuleCategory.PYPROJECT, ValidationLayer.STANDARD_WHL),
            (RuleCategory.FILE_STRUCTURE, ValidationLayer.STANDARD_WHL),
            (RuleCategory.MIRI_METADATA, ValidationLayer.MIRI_COMPLIANCE),
            (RuleCategory.MIRI_API, ValidationLayer.MIRI_COMPLIANCE),
            (RuleCategory.MIRI_PATTERNS, ValidationLayer.MIRI_COMPLIANCE),
            (RuleCategory.PERFORMANCE, ValidationLayer.QUALITY_ASSESSMENT),
            (RuleCategory.STYLE, ValidationLayer.QUALITY_ASSESSMENT),
            (RuleCategory.TYPING, ValidationLayer.QUALITY_ASSESSMENT),
            (RuleCategory.DOCUMENTATION, ValidationLayer.QUALITY_ASSESSMENT),
            (RuleCategory.TESTING, ValidationLayer.QUALITY_ASSESSMENT),
            (RuleCategory.SECURITY, ValidationLayer.BEST_PRACTICES),
        ],
    )
    def test_route(self, category: RuleCategory, layer: ValidationLayer) -> None:
        """Each category reaches the layer the chain sent it to."""
        assert layer_for(category) is layer

    def test_documentation_is_docs_not_documentation(self) -> None:
        """The spelling the chain matched on was never a member.

        Both the quality branch and the changelog branch listed
        `documentation`; the member's value is `docs`.
        """
        assert RuleCategory.DOCUMENTATION.value == "docs"
        assert "documentation" not in {c.value for c in RuleCategory}


class TestInvalidation:
    """Which layers their own errors invalidate."""

    def test_two_layers_do_not_invalidate(self) -> None:
        """The preserved divergence, named rather than spelled inline."""
        assert (
            frozenset(
                {ValidationLayer.QUALITY_ASSESSMENT, ValidationLayer.BEST_PRACTICES}
            )
            == LAYERS_NOT_INVALIDATED_BY_ERRORS
        )

    @pytest.mark.parametrize(
        ("layer", "expected"),
        [
            (ValidationLayer.STANDARD_WHL, True),
            (ValidationLayer.MIRI_COMPLIANCE, True),
            (ValidationLayer.EXTERNAL_TOOLS, True),
            (ValidationLayer.CHANGELOG, True),
            (ValidationLayer.QUALITY_ASSESSMENT, False),
            (ValidationLayer.BEST_PRACTICES, False),
        ],
    )
    def test_invalidation_per_layer(
        self, layer: ValidationLayer, expected: bool
    ) -> None:
        """Each layer keeps the behaviour it had."""
        assert invalidates_on_error(layer) is expected


class TestUnroutedIsReported:
    """The branch the chain did not have."""

    def test_unrouted_category_is_logged_and_not_silently_dropped(
        self, caplog: pytest.LogCaptureFixture, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """A category with no layer is reported, not passed over.

        Simulated by removing a route, which is the state a newly-added
        RuleCategory member would be in. The old chain had no terminal
        branch, so this case produced no log line at all.
        """
        from miri_py.linter.linting import rule_execution
        from miri_py.linter.models.results import (
            BestPracticesResult,
            ExternalToolsResult,
            MIRIComplianceResult,
            QualityAssessmentResult,
            StandardWHLResult,
        )
        from miri_py.linter.rules.models import RuleSeverity
        from miri_py.linter.validators.changelog_validator import (
            ChangelogValidationResult,
        )

        pruned = {
            k: v
            for k, v in LAYER_FOR_CATEGORY.items()
            if k is not RuleCategory.SECURITY
        }
        monkeypatch.setattr(
            "miri_py.linter.linting.layer_routing.LAYER_FOR_CATEGORY", pruned
        )

        issue = ValidationIssue(
            rule_code="SEC001",
            rule_name="unrouted",
            category=RuleCategory.SECURITY,
            severity=RuleSeverity.ERROR,
            message="finding with nowhere to go",
        )
        # These layer models declare required fields with no defaults,
        # so they cannot be built empty. Only their identity matters here.
        best_practices = BestPracticesResult.model_construct()

        with caplog.at_level(logging.WARNING):
            rule_execution.RuleExecution._integrate_rule_issues(
                object.__new__(rule_execution.RuleExecution),
                [issue],
                StandardWHLResult.model_construct(),
                ExternalToolsResult.model_construct(),
                MIRIComplianceResult.model_construct(),
                QualityAssessmentResult.model_construct(),
                best_practices,
                ChangelogValidationResult.model_construct(),
            )

        assert "no layer routes rule category" in caplog.text
        assert "security" in caplog.text
        assert best_practices.errors == []

    def test_routing_restored_after_the_patch(self) -> None:
        """The table is module state; the patch above must not leak."""
        assert unrouted_categories() == frozenset()
