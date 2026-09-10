"""What a rule decides about itself."""

import pytest

from miri_py.linter.rules.models import (
    Rule,
    RuleCategory,
    RuleConfig,
    RuleSeverity,
)
from miri_py.linter.rules.registry import RuleRegistry


def make_rule(code: str, **overrides) -> Rule:
    """A rule with the required fields filled in."""
    fields = {
        "code": code,
        "name": code,
        "category": RuleCategory.METADATA,
        "severity": RuleSeverity.ERROR,
        "short_message": "s",
        "long_message": "l",
        "validator_class": "miri_py.linter.rules.validators.MiriMetadataValidator",
    }
    return Rule(**{**fields, **overrides})


@pytest.mark.unit
class TestEnabledUnderConfig:
    """A rule shipped disabled stays disabled."""

    def test_a_disabled_rule_does_not_run(self):
        """The registry's third test read `rule.enabled or rule.code not
        in config.disabled_rules`, and the first test had already
        excluded every disabled code — so the right-hand side was always
        true and `enabled` was never consulted."""
        assert not make_rule("X-001", enabled=False).is_enabled_under(RuleConfig())

    def test_an_enabled_rule_runs(self):
        """The ordinary case."""
        assert make_rule("X-002").is_enabled_under(RuleConfig())

    def test_the_two_registry_paths_agree(self):
        """With no config the registry honoured `enabled`; with one it
        did not, so the same rule was in or out depending on whether a
        config was passed."""
        registry = RuleRegistry()
        registry.register_rule(make_rule("X-001", enabled=False))
        registry.register_rule(make_rule("X-002"))

        assert [rule.code for rule in registry.get_enabled_rules()] == ["X-002"]
        assert [
            rule.code for rule in registry.get_enabled_rules(RuleConfig())
        ] == ["X-002"]

    def test_an_explicitly_disabled_rule_does_not_run(self):
        """A code in `disabled_rules` is out whatever it declares."""
        rule = make_rule("X-003")
        assert not rule.is_enabled_under(RuleConfig(disabled_rules=["X-003"]))

    def test_a_rule_in_a_disabled_category_does_not_run(self):
        """Category gating is unchanged."""
        rule = make_rule("X-004")
        config = RuleConfig(enabled_categories=[RuleCategory.SECURITY])
        assert not rule.is_enabled_under(config)


@pytest.mark.unit
class TestMatches:
    """The three filters, asked once."""

    def test_no_filters_admits_everything(self):
        """`filter_rules` passes None for a filter it was not given."""
        assert make_rule("X-005").matches()

    def test_each_filter_can_exclude(self):
        """Category, severity and tags each stand alone."""
        rule = make_rule("X-006", tags=["packaging"])
        assert rule.matches(categories=[RuleCategory.METADATA])
        assert not rule.matches(categories=[RuleCategory.SECURITY])
        assert rule.matches(severities=[RuleSeverity.ERROR])
        assert not rule.matches(severities=[RuleSeverity.WARNING])
        assert rule.matches(tags=["packaging", "other"])
        assert not rule.matches(tags=["other"])


@pytest.mark.unit
class TestValidatorReference:
    """The dotted path, split once."""

    def test_a_dotted_path_splits(self):
        """Read five times in one method before this."""
        reference = make_rule("X-007").validator_reference()
        assert reference.class_name == "MiriMetadataValidator"
        assert reference.module_path == "miri_py.linter.rules.validators"
        assert reference.dotted.endswith(reference.class_name)

    def test_a_bare_name_is_refused(self):
        """`rsplit(".", 1)` answered with an empty module path and an
        ImportError naming nothing."""
        rule = make_rule("X-008").model_copy(update={"validator_class": "Bare"})
        with pytest.raises(ValueError, match="dotted path"):
            rule.validator_reference()
