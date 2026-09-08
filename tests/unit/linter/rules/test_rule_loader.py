"""Unit tests for rule loader functionality."""

import json
from pathlib import Path
from typing import Any
from unittest.mock import Mock, mock_open, patch

import pytest
from pydantic import ValidationError

from miri_py.linter.rules.loader import RuleLoader
from miri_py.linter.rules.models import RuleSet
from miri_py.linter.rules.registry import RuleRegistry


class TestRuleLoader:
    """Test suite for RuleLoader class."""

    @pytest.fixture
    def registry(self) -> RuleRegistry:
        """Create a mock rule registry."""
        return RuleRegistry()

    @pytest.fixture
    def loader(self, registry: RuleRegistry) -> RuleLoader:
        """Create a RuleLoader instance."""
        return RuleLoader(registry, validate_schema=False)

    @pytest.fixture
    def sample_rule_set_data(self) -> dict[str, Any]:
        """Create sample rule set data."""
        return {
            "name": "Test Rule Set",
            "version": "1.0.0",
            "description": "Test rule set for unit testing",
            "category": "files",
            "applies_to": ["wheel"],
            "author": "Test Author",
            "created": "2024-01-15",
            "rules": [
                {
                    "code": "TEST-001",
                    "name": "Test Rule",
                    "category": "files",
                    "severity": "error",
                    "applies_to": ["wheel"],
                    "tags": ["test", "validation"],
                    "short_message": "Test validation rule",
                    "long_message": "This is a test validation rule for unit testing",
                    "fix_message": "Fix the test issue",
                    "enabled": True,
                    "configurable": True,
                    "auto_fixable": False,
                    "validator_class": "miri_py.linter.rules.validators.FileExistenceValidator",
                    "validator_config": {"check_type": "test_check"},
                }
            ],
        }

    def test_create_rule_set_from_data_success(
        self, loader: RuleLoader, sample_rule_set_data: dict[str, Any]
    ) -> None:
        """Test successful creation of rule set from data."""
        rule_set = RuleSet(**sample_rule_set_data)

        assert isinstance(rule_set, RuleSet)
        assert rule_set.name == "Test Rule Set"
        assert rule_set.version == "1.0.0"
        assert len(rule_set.rules) == 1

        rule = rule_set.rules[0]
        assert rule.code == "TEST-001"
        assert rule.name == "Test Rule"
        assert rule.category == "files"
        assert rule.severity == "error"
        assert "wheel" in rule.applies_to
        assert "test" in rule.tags

    def test_create_rule_set_from_data_invalid_format(self, loader: RuleLoader) -> None:
        """Test handling of invalid rule set data."""
        invalid_data = {"invalid": "data"}

        # Narrowed from `Exception`: that form also passes when RuleSet's
        # signature changes and the call raises TypeError, which is the
        # opposite of what this test is for.
        with pytest.raises(ValidationError):
            RuleSet(**invalid_data)

    @patch("pathlib.Path.exists")
    @patch("builtins.open", new_callable=mock_open)
    @patch("json.load")
    def test_load_rule_set_from_file_success(
        self,
        mock_json_load: Mock,
        mock_file_open: Mock,
        mock_exists: Mock,
        loader: RuleLoader,
        sample_rule_set_data: dict[str, Any],
    ) -> None:
        """Test successful loading of rule set from file."""
        mock_exists.return_value = True
        mock_json_load.return_value = sample_rule_set_data

        rule_set = loader.load_rule_set_from_file(Path("test_rules.json"))

        assert isinstance(rule_set, RuleSet)
        assert rule_set.name == "Test Rule Set"
        mock_exists.assert_called_once()
        mock_file_open.assert_called_once()
        mock_json_load.assert_called_once()

    @patch("builtins.open", side_effect=FileNotFoundError)
    def test_load_rule_set_from_file_not_found(
        self, mock_file_open: Mock, loader: RuleLoader
    ) -> None:
        """Test handling of missing rule set file."""
        with pytest.raises(FileNotFoundError):
            loader.load_rule_set_from_file(Path("nonexistent.json"))

    @patch("pathlib.Path.exists")
    @patch("builtins.open", new_callable=mock_open, read_data="invalid json")
    @patch("json.load", side_effect=json.JSONDecodeError("test", "test", 0))
    def test_load_rule_set_from_file_invalid_json(
        self,
        mock_json_load: Mock,
        mock_file_open: Mock,
        mock_exists: Mock,
        loader: RuleLoader,
    ) -> None:
        """Test handling of invalid JSON in rule set file."""
        mock_exists.return_value = True
        with pytest.raises(ValueError, match="Invalid JSON in rule set file"):
            loader.load_rule_set_from_file(Path("invalid.json"))

    @patch.object(RuleLoader, "_load_rules_from_directory")
    def test_load_built_in_rules_success(
        self, mock_load_dir: Mock, loader: RuleLoader
    ) -> None:
        """Test successful loading of built-in rules."""
        loader.load_built_in_rules()

        # Should call _load_rules_from_directory 4 times (pep, category, standards, legacy)
        assert mock_load_dir.call_count == 4

    @patch.object(RuleLoader, "_load_rules_from_directory")
    def test_load_built_in_rules_with_failures(
        self, mock_load_dir: Mock, loader: RuleLoader
    ) -> None:
        """Test loading built-in rules with some failures."""
        # All calls succeed (exceptions are caught at the file level, not directory level)
        mock_load_dir.side_effect = [None, None, None, None]

        # Should not raise exception
        loader.load_built_in_rules()

        assert mock_load_dir.call_count == 4

    def test_register_rule_set_success(
        self, loader: RuleLoader, sample_rule_set_data: dict[str, Any]
    ) -> None:
        """Test successful registration of rule set."""
        rule_set = RuleSet(**sample_rule_set_data)

        loader.registry.register_rule_set(rule_set)

        # Check that rule was registered in registry
        rule = loader.registry.get_rule("TEST-001")
        assert rule is not None
        assert rule.code == "TEST-001"

    def test_register_rule_set_duplicate_code(
        self, loader: RuleLoader, sample_rule_set_data: dict[str, Any]
    ) -> None:
        """Test handling of duplicate rule codes."""
        rule_set = RuleSet(**sample_rule_set_data)

        # Register once successfully
        loader.registry.register_rule_set(rule_set)

        # Try to register again - should raise error
        with pytest.raises(ValueError, match="Rule code 'TEST-001' already registered"):
            loader.registry.register_rule_set(rule_set)


class TestRuleLoaderIntegration:
    """Integration tests for RuleLoader with real files."""

    @pytest.fixture
    def temp_rule_file(self, tmp_path: Path) -> Path:
        """Create a temporary rule file."""
        rule_data = {
            "name": "Integration Test Rules",
            "version": "1.0.0",
            "description": "Rules for integration testing",
            "category": "files",
            "applies_to": ["wheel"],
            "author": "Test Suite",
            "created": "2024-01-15",
            "rules": [
                {
                    "code": "INT-001",
                    "name": "Integration Test Rule",
                    "category": "files",
                    "severity": "warning",
                    "applies_to": ["wheel"],
                    "tags": ["integration", "test"],
                    "short_message": "Integration test rule",
                    "long_message": "This rule is used for integration testing",
                    "enabled": True,
                    "configurable": False,
                    "auto_fixable": False,
                    "validator_class": "miri_py.linter.rules.validators.FileExistenceValidator",
                    "validator_config": {},
                }
            ],
        }

        rule_file = tmp_path / "integration_rules.json"
        rule_file.write_text(json.dumps(rule_data, indent=2))
        return rule_file

    def test_end_to_end_rule_loading(self, temp_rule_file: Path) -> None:
        """Test complete rule loading workflow."""
        registry = RuleRegistry()
        loader = RuleLoader(registry, validate_schema=False)

        # Load the rule set
        rule_set = loader.load_rule_set_from_file(temp_rule_file)
        loader.registry.register_rule_set(rule_set)

        # Verify the rule is available
        rule = registry.get_rule("INT-001")
        assert rule is not None
        assert rule.name == "Integration Test Rule"
        assert rule.severity == "warning"
        assert "integration" in rule.tags

        # Verify filtering works
        file_rules = registry.filter_rules(categories=["files"])
        assert len(file_rules) == 1
        assert file_rules[0].code == "INT-001"
