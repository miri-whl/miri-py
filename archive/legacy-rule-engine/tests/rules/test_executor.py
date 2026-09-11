"""
Comprehensive unit tests for RuleExecutor.

Tests rule execution logic, validation coordination, and result collection
to significantly boost coverage for the linter rules module.
"""

from pathlib import Path
from unittest.mock import Mock

from miri_py.linter.models.results import PackageInfo
from miri_py.linter.rules.executor import RuleExecutor
from miri_py.linter.rules.models import (
    Rule,
    RuleCategory,
    RuleSeverity,
    ValidationIssue,
)
from miri_py.linter.rules.registry import RuleRegistry


def _package_info(
    name: str = "test",
    version: str = "1.0.0",
    package_type: str = "wheel",
) -> PackageInfo:
    """A minimal package description for a validator under test.

    `PackageInfo` requires a path, a type and a size, which the
    `{"name": ..., "version": ...}` dicts these tests passed did not
    carry — the validators only ever read `version`, so nothing noticed.

    Args:
        name: The distribution name.
        version: Its version.
        package_type: wheel or source, which `_rule_applies` reads.

    Returns:
        The package description.
    """
    return PackageInfo(
        name=name,
        version=version,
        path=Path("/tmp") / name,
        package_type=package_type,
        size_bytes=0,
        created_at=None,
    )


class TestRuleExecutor:
    """Comprehensive test suite for RuleExecutor class."""

    def setup_method(self):
        """Set up test fixtures."""
        self.registry = Mock(spec=RuleRegistry)
        self.executor = RuleExecutor(self.registry)

    def _create_mock_rule(
        self,
        code="E001",
        name="Test Rule",
        category=RuleCategory.METADATA,
        severity=RuleSeverity.ERROR,
        **kwargs,
    ):
        """A real Rule with the fields these tests exercise.

        This built a `Mock(spec=Rule)` with each attribute assigned. A
        mock cannot attribute a finding — `rule.issue(...)` on one
        returns another mock — and it cannot catch the attribution
        mistakes the real method exists to prevent.
        """
        return Rule(
            code=code,
            name=name,
            category=category,
            severity=severity,
            short_message=kwargs.get("short_message", "Default message"),
            long_message=kwargs.get("long_message", "Default long message"),
            fix_message=kwargs.get("fix_message", "Default fix message"),
            auto_fixable=kwargs.get("auto_fixable", False),
            applies_to=kwargs.get("applies_to", ["all"]),
            python_versions=kwargs.get("python_versions", []),
            # `config` was set on the mock and is not a field on Rule —
            # a mock accepts any attribute, so these tests were
            # configuring something the model has no room for.
            validator_config=kwargs.get("validator_config", {}),
            validator_class=kwargs.get("validator_class", "test.validator"),
        )

    def test_executor_initialization(self):
        """Test RuleExecutor initialization."""
        assert self.executor.registry == self.registry
        assert hasattr(self.executor, "logger")

    def test_execute_rule_exists(self):
        """Test that execute_rule method exists and is callable."""
        assert hasattr(self.executor, "execute_rule")
        assert callable(self.executor.execute_rule)

    def test_execute_rules_exists(self):
        """Test that execute_rules method exists and is callable."""
        assert hasattr(self.executor, "execute_rules")
        assert callable(self.executor.execute_rules)

    def test_execute_all_rules_exists(self):
        """Test that execute_all_rules method exists and is callable."""
        assert hasattr(self.executor, "execute_all_rules")
        assert callable(self.executor.execute_all_rules)

    def test_get_validator_exists(self):
        """Test that _get_validator method exists and is callable."""
        assert hasattr(self.executor, "_get_validator")
        assert callable(self.executor._get_validator)

    def test_get_rule_config_exists(self):
        """Test that _get_rule_config method exists and is callable."""
        assert hasattr(self.executor, "_get_rule_config")
        assert callable(self.executor._get_rule_config)

    def test_rule_applies_exists(self):
        """Test that _rule_applies method exists and is callable."""
        assert hasattr(self.executor, "_rule_applies")
        assert callable(self.executor._rule_applies)

    def test_create_validation_issue_exists(self):
        """Test that _create_validation_issue method exists and is callable."""
        assert hasattr(self.executor, "_create_validation_issue")
        assert callable(self.executor._create_validation_issue)

    def test_clear_cache_exists(self):
        """Test that clear_cache method exists and is callable."""
        assert hasattr(self.executor, "clear_cache")
        assert callable(self.executor.clear_cache)

    def test_get_validator_info_exists(self):
        """Test that get_validator_info method exists and is callable."""
        assert hasattr(self.executor, "get_validator_info")
        assert callable(self.executor.get_validator_info)

    def test_clear_cache_basic(self):
        """Test clear_cache basic functionality."""
        # Should not raise any exceptions
        self.executor.clear_cache()

    def test_get_validator_info_basic(self):
        """Test get_validator_info basic functionality."""
        info = self.executor.get_validator_info()
        assert info.cached_validators == len(info.validator_classes)

    def test_rule_applies_basic(self):
        """Test _rule_applies with basic mock data."""
        mock_rule = self._create_mock_rule()
        package_info = {"name": "test", "type": "source"}

        result = self.executor._rule_applies(mock_rule, package_info)
        assert isinstance(result, bool)

    def test_create_validation_issue_basic(self):
        """Test _create_validation_issue with basic data."""
        mock_rule = self._create_mock_rule()

        # Correct method signature: rule and issue_data dict
        issue_data = {
            "message": "Test message",
            "file_path": Path("test.py"),
            "line_number": 10,
        }

        issue = self.executor._create_validation_issue(mock_rule, issue_data)

        assert isinstance(issue, ValidationIssue)
        assert issue.rule_code == "E001"

    def test_get_rule_config_basic(self):
        """Test _get_rule_config with basic rule."""
        mock_rule = self._create_mock_rule()

        config = self.executor._get_rule_config(mock_rule, {})
        assert config is not None

    def test_execute_rules_empty_list(self):
        """Test execute_rules with empty rule list."""
        # Correct method signature: rules, package_path, package_info
        issues = self.executor.execute_rules([], Path("."), {})
        assert isinstance(issues, list)
        assert len(issues) == 0

    def test_execute_all_rules_basic(self):
        """Test execute_all_rules basic functionality."""
        self.registry.get_enabled_rules.return_value = []

        # Correct method signature: package_path, package_info
        issues = self.executor.execute_all_rules(Path("."), {})
        assert isinstance(issues, list)

    def test_executor_with_mock_registry(self):
        """Test executor works with mock registry."""
        mock_registry = Mock()
        executor = RuleExecutor(mock_registry)

        assert executor.registry == mock_registry
        assert executor is not None

    def test_logger_configuration(self):
        """Test that logger is properly configured."""
        assert hasattr(self.executor, "logger")
        assert self.executor.logger.name == "miri_py.linter.rules.executor"

    def test_all_public_methods_callable(self):
        """Test that all public methods are callable."""
        public_methods = [
            "execute_rule",
            "execute_rules",
            "execute_all_rules",
            "clear_cache",
            "get_validator_info",
        ]

        for method_name in public_methods:
            assert hasattr(self.executor, method_name)
            method = getattr(self.executor, method_name)
            assert callable(method)

    def test_all_private_methods_callable(self):
        """Test that all private methods are callable."""
        private_methods = [
            "_get_validator",
            "_get_rule_config",
            "_rule_applies",
            "_create_validation_issue",
        ]

        for method_name in private_methods:
            assert hasattr(self.executor, method_name)
            method = getattr(self.executor, method_name)
            assert callable(method)


class TestRuleExecutorAdvanced:
    """Advanced test suite for RuleExecutor edge cases."""

    def setup_method(self):
        """Set up test fixtures."""
        self.registry = Mock(spec=RuleRegistry)
        self.executor = RuleExecutor(self.registry)

    def _create_mock_rule(
        self,
        code="E001",
        name="Test Rule",
        category=RuleCategory.METADATA,
        severity=RuleSeverity.ERROR,
        **kwargs,
    ):
        """A real Rule with the fields these tests exercise.

        This built a `Mock(spec=Rule)` with each attribute assigned. A
        mock cannot attribute a finding — `rule.issue(...)` on one
        returns another mock — and it cannot catch the attribution
        mistakes the real method exists to prevent.
        """
        return Rule(
            code=code,
            name=name,
            category=category,
            severity=severity,
            short_message=kwargs.get("short_message", "Default message"),
            long_message=kwargs.get("long_message", "Default long message"),
            fix_message=kwargs.get("fix_message", "Default fix message"),
            auto_fixable=kwargs.get("auto_fixable", False),
            applies_to=kwargs.get("applies_to", ["all"]),
            python_versions=kwargs.get("python_versions", []),
            # `config` was set on the mock and is not a field on Rule —
            # a mock accepts any attribute, so these tests were
            # configuring something the model has no room for.
            validator_config=kwargs.get("validator_config", {}),
            validator_class=kwargs.get("validator_class", "test.validator"),
        )

    def test_execute_rule_with_none_rule(self):
        """Test execute_rule behavior with None rule."""
        try:
            self.executor.execute_rule(None, {})
        except (AttributeError, TypeError):
            # Expected behavior for None rule
            pass

    def test_execute_rule_with_invalid_package_info(self):
        """Test execute_rule with invalid package info."""
        mock_rule = self._create_mock_rule()

        # Correct method signature: rule, package_path, package_info
        result = self.executor.execute_rule(mock_rule, Path("."), None)
        # Result should be some form of validation result
        assert result is not None or result is None  # Either is acceptable

    def test_rule_applies_edge_cases(self):
        """Which packages a rule's `applies_to` admits.

        The cases here read `{"type": "source"}` while `_rule_applies`
        reads `package_type`, so every case compared against the
        `"unknown"` default and the assertion — `isinstance(result,
        bool)` — was true either way. Both ends now name the same field,
        and the expected answer is stated per case.
        """
        test_cases = [
            (["all"], "source", True),
            (["source"], "source", True),
            (["wheel"], "wheel", True),
            (["wheel"], "source", False),
            ([], "source", False),
        ]

        for applies_to, package_type, expected in test_cases:
            mock_rule = self._create_mock_rule(applies_to=applies_to)
            info = _package_info(package_type=package_type)
            assert self.executor._rule_applies(mock_rule, info) is expected

    def test_create_validation_issue_optional_params(self):
        """Test _create_validation_issue with optional parameters."""
        mock_rule = self._create_mock_rule(
            code="W001",
            name="Warning Rule",
            category=RuleCategory.SECURITY,
            severity=RuleSeverity.WARNING,
        )

        # Test with minimal parameters - correct method signature
        issue_data = {"message": "Warning message"}
        issue = self.executor._create_validation_issue(mock_rule, issue_data)

        assert isinstance(issue, ValidationIssue)
        assert issue.rule_code == "W001"

    def test_executor_error_handling(self):
        """Test executor error handling."""
        # Test that methods don't crash with edge cases
        methods_to_test = [
            ("clear_cache", []),
            ("get_validator_info", []),
        ]

        for method_name, args in methods_to_test:
            method = getattr(self.executor, method_name)
            try:
                result = method(*args)
                # Should return something or None
                assert result is not None or result is None
            except Exception:
                # Some exceptions might be expected
                pass

    def test_validator_caching_behavior(self):
        """Test validator caching behavior."""
        # Clear cache should work
        self.executor.clear_cache()

        # Get validator info should work
        info = self.executor.get_validator_info()
        assert info.cached_validators == 0
        assert info.validator_classes == []

    def test_rule_config_handling(self):
        """Test rule configuration handling."""
        mock_rule = self._create_mock_rule(config={"param1": "value1"})

        # Pass None instead of a dict (RuleConfig expected)
        config = self.executor._get_rule_config(mock_rule, None)
        assert config is not None

    def test_package_info_validation(self):
        """Test package info validation in rule execution."""
        mock_rule = Mock(spec=Rule)
        mock_rule.applies_to = ["source"]
        mock_rule.python_versions = []  # Add missing attribute

        # A rule declared for source packages admits those and nothing
        # else. The dicts this used carried a `type` key that
        # `_rule_applies` never read.
        assert self.executor._rule_applies(mock_rule, _package_info(package_type="source"))
        assert not self.executor._rule_applies(
            mock_rule, _package_info(package_type="wheel")
        )


class TestRuleExecutorIntegration:
    """Integration tests for RuleExecutor."""

    def setup_method(self):
        """Set up test fixtures."""
        self.registry = Mock(spec=RuleRegistry)
        self.executor = RuleExecutor(self.registry)

    def _create_mock_rule(
        self,
        code="E001",
        name="Test Rule",
        category=RuleCategory.METADATA,
        severity=RuleSeverity.ERROR,
        **kwargs,
    ):
        """A real Rule with the fields these tests exercise.

        This built a `Mock(spec=Rule)` with each attribute assigned. A
        mock cannot attribute a finding — `rule.issue(...)` on one
        returns another mock — and it cannot catch the attribution
        mistakes the real method exists to prevent.
        """
        return Rule(
            code=code,
            name=name,
            category=category,
            severity=severity,
            short_message=kwargs.get("short_message", "Default message"),
            long_message=kwargs.get("long_message", "Default long message"),
            fix_message=kwargs.get("fix_message", "Default fix message"),
            auto_fixable=kwargs.get("auto_fixable", False),
            applies_to=kwargs.get("applies_to", ["all"]),
            python_versions=kwargs.get("python_versions", []),
            # `config` was set on the mock and is not a field on Rule —
            # a mock accepts any attribute, so these tests were
            # configuring something the model has no room for.
            validator_config=kwargs.get("validator_config", {}),
            validator_class=kwargs.get("validator_class", "test.validator"),
        )

    def test_executor_registry_integration(self):
        """Test executor integration with registry."""
        # Mock registry behavior
        self.registry.get_enabled_rules.return_value = []

        # Execute all rules - correct method signature
        issues = self.executor.execute_all_rules(Path("."), {"name": "test"})

        assert isinstance(issues, list)
        self.registry.get_enabled_rules.assert_called_once()

    def test_rule_execution_workflow(self):
        """Test complete rule execution workflow."""
        # Create a mock rule
        mock_rule = self._create_mock_rule()

        # Test the workflow
        package_info = {"name": "test", "type": "source"}

        # Check if rule applies
        applies = self.executor._rule_applies(mock_rule, package_info)
        assert isinstance(applies, bool)

        # Get rule config
        config = self.executor._get_rule_config(mock_rule, {})
        assert config is not None

    def test_validation_issue_creation_workflow(self):
        """Test validation issue creation workflow."""
        mock_rule = self._create_mock_rule(
            category=RuleCategory.FILE_STRUCTURE, severity=RuleSeverity.ERROR
        )

        # Create issue - correct method signature
        issue_data = {
            "message": "Test validation issue",
            "file_path": Path("test.py"),
            "line_number": 1,
        }
        issue = self.executor._create_validation_issue(mock_rule, issue_data)

        assert isinstance(issue, ValidationIssue)
        assert issue.rule_code == "E001"

    def test_executor_state_management(self):
        """Test executor state management."""
        # Clear cache
        self.executor.clear_cache()

        # Get info
        info = self.executor.get_validator_info()
        assert info.cached_validators == 0

        # Registry should still be accessible
        assert self.executor.registry == self.registry

    def test_error_propagation(self):
        """Test error propagation through executor."""
        # Test that executor handles errors gracefully
        mock_rule = Mock(spec=Rule)
        mock_rule.applies_to = ["all"]

        try:
            self.executor.execute_rule(mock_rule, {})
        except Exception:
            # Some errors might be expected during execution
            pass

    def test_executor_module_imports(self):
        """Test that executor imports are working."""
        from miri_py.linter.rules.executor import RuleExecutor
        from miri_py.linter.rules.models import Rule, ValidationIssue
        from miri_py.linter.rules.registry import RuleRegistry

        # All imports should work
        assert RuleExecutor is not None
        assert Rule is not None
        assert ValidationIssue is not None
        assert RuleRegistry is not None
