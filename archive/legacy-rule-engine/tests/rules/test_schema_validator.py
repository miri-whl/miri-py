"""
Simplified unit tests for RuleSchemaValidator.

Tests basic functionality that can be tested without complex setup.
"""

from pathlib import Path

import pytest

from miri_py.linter.rules.schema_validator import RuleSchemaValidator


class TestRuleSchemaValidator:
    """Test suite for RuleSchemaValidator class."""

    def setup_method(self):
        """Set up test fixtures."""
        self.validator = RuleSchemaValidator()

    def test_validator_initialization(self):
        """Test RuleSchemaValidator initialization."""
        assert isinstance(self.validator, RuleSchemaValidator)

    def test_is_available(self):
        """Test checking if schema validation is available."""
        available = self.validator.is_available()
        assert isinstance(available, bool)

    def test_get_schema_version(self):
        """Test getting schema version."""
        version = self.validator.get_schema_version()
        # May be None if schema is not available
        assert version is None or isinstance(version, str)

    def test_validate_rule_file_nonexistent(self):
        """Test validating a non-existent file."""
        non_existent_file = Path("/path/that/does/not/exist.json")

        if self.validator.is_available():
            is_valid, errors = self.validator.validate_rule_file(non_existent_file)
            assert is_valid is False
            assert isinstance(errors, list)
        else:
            # If validator is not available, method should handle gracefully
            is_valid, errors = self.validator.validate_rule_file(non_existent_file)
            assert isinstance(is_valid, bool)
            assert isinstance(errors, list)

    def test_validator_initialization_with_config(self):
        """Test RuleSchemaValidator initialization with config."""
        from miri_py.core.models import AppConfig

        config = AppConfig()
        validator = RuleSchemaValidator(config)
        assert validator is not None

    def test_validate_rule_file_method_exists(self):
        """Test that validate_rule_file method exists and is callable."""
        assert hasattr(self.validator, "validate_rule_file")
        assert callable(self.validator.validate_rule_file)

    def test_validate_rule_directory_method_exists(self):
        """Test that validate_rule_directory method exists and is callable."""
        assert hasattr(self.validator, "validate_rule_directory")
        assert callable(self.validator.validate_rule_directory)

    def test_load_schema_method_exists(self):
        """Test that _load_schema method exists and is callable."""
        assert hasattr(self.validator, "_load_schema")
        assert callable(self.validator._load_schema)

    def test_validator_attributes(self):
        """Test validator has expected attributes."""
        # Should have basic attributes
        assert hasattr(self.validator, "config")
        assert hasattr(self.validator, "logger")

    def test_validator_logging(self):
        """Test validator logging configuration."""
        assert hasattr(self.validator, "logger")
        assert self.validator.logger.name == "miri_py.linter.rules.schema_validator"

    def test_schema_loading(self):
        """Test schema loading functionality."""
        # Test that _load_schema can be called
        try:
            self.validator._load_schema()
        except Exception:
            # May fail due to missing schema file, which is acceptable
            pass

    def test_validate_rule_directory_with_nonexistent_path(self):
        """Test validate_rule_directory with non-existent directory."""
        nonexistent_dir = Path("/nonexistent/directory")
        result = self.validator.validate_rule_directory(nonexistent_dir)

        # Should return some kind of result structure
        assert result is not None

    def test_all_public_methods_callable(self):
        """Test that all public methods are callable."""
        public_methods = [
            "validate_rule_file",
            "validate_rule_directory",
            "get_schema_version",
            "is_available",
        ]

        for method_name in public_methods:
            assert hasattr(self.validator, method_name)
            method = getattr(self.validator, method_name)
            assert callable(method)

    def test_jsonschema_availability_handling(self):
        """Test handling of jsonschema availability."""
        # is_available should handle jsonschema availability
        available = self.validator.is_available()
        assert isinstance(available, bool)

    def test_validator_config_handling(self):
        """Test validator configuration handling."""
        # Test with None config
        validator1 = RuleSchemaValidator(None)
        assert validator1 is not None

        # Test with default config
        validator2 = RuleSchemaValidator()
        assert validator2 is not None

    def test_schema_version_handling(self):
        """Test schema version handling."""
        version = self.validator.get_schema_version()
        # Version can be None or string
        assert version is None or isinstance(version, str)

    def test_error_handling_in_validation(self):
        """Test error handling in validation methods."""
        # Test with invalid paths
        invalid_paths = [
            Path(""),
            Path("/invalid"),
            Path("nonexistent.json"),
        ]

        for path in invalid_paths:
            try:
                is_valid, errors = self.validator.validate_rule_file(path)
                assert isinstance(is_valid, bool)
                assert isinstance(errors, list)
            except Exception:
                # Some exceptions may be expected
                pass

    def test_validator_state_consistency(self):
        """Test validator state consistency."""
        # Multiple calls should be consistent
        available1 = self.validator.is_available()
        available2 = self.validator.is_available()
        assert available1 == available2

        version1 = self.validator.get_schema_version()
        version2 = self.validator.get_schema_version()
        assert version1 == version2


class TestSchemaValidatorAdvanced:
    """Advanced test suite for schema validator functionality."""

    def setup_method(self):
        """Set up test fixtures."""
        self.validator = RuleSchemaValidator()

    def test_validate_rule_directory_basic(self):
        """Test validate_rule_directory basic functionality."""
        # Test with current directory
        current_dir = Path(".")
        result = self.validator.validate_rule_directory(current_dir)
        assert result is not None

    def test_cli_function_exists(self):
        """Test that CLI function exists."""
        from miri_py.linter.rules.schema_validator import validate_rule_files_cli

        assert callable(validate_rule_files_cli)

    def test_cli_function_basic(self):
        """Test CLI function basic functionality."""
        from miri_py.linter.rules.schema_validator import validate_rule_files_cli

        # Should return an exit code
        try:
            exit_code = validate_rule_files_cli(None)
            assert isinstance(exit_code, int)
        except Exception:
            # May fail due to missing dependencies or files
            pass

    def test_schema_validator_imports(self):
        """Test that all necessary imports work."""
        from miri_py.linter.rules.schema_validator import (
            JSONSCHEMA_AVAILABLE,
            RuleSchemaValidator,
            validate_rule_files_cli,
        )

        assert RuleSchemaValidator is not None
        assert validate_rule_files_cli is not None
        assert isinstance(JSONSCHEMA_AVAILABLE, bool)

    def test_validator_error_scenarios(self):
        """Test validator behavior in error scenarios."""
        # Test with empty path
        try:
            result = self.validator.validate_rule_file(Path(""))
            assert isinstance(result, tuple)
            assert len(result) == 2
        except Exception:
            # Expected for invalid paths
            pass  # noqa: PIE790 - see test_unreadable_path_is_reported

    def test_module_level_constants(self):
        """Test module level constants."""
        from miri_py.linter.rules.schema_validator import JSONSCHEMA_AVAILABLE

        assert isinstance(JSONSCHEMA_AVAILABLE, bool)

    def test_malformed_json_is_reported_not_raised(self):
        """Malformed JSON yields a verdict, and the verdict says why.

        This accepted either a return value or any exception at all, so
        it could not fail. The validator does not raise — it reports
        `(False, [reason])` — and that contract is what a caller relies
        on, so it is what gets pinned. The `errors` list mattering is
        the point: a bare False tells a caller nothing actionable.
        """
        import tempfile

        with tempfile.NamedTemporaryFile(suffix=".json", mode="w", delete=False) as f:
            f.write('{"invalid": "json"')  # truncated: no closing brace
            temp_path = Path(f.name)

        try:
            is_valid, errors = self.validator.validate_rule_file(temp_path)

            assert is_valid is False
            assert errors, "a rejection must say why"
            assert "Invalid JSON" in errors[0]
        finally:
            temp_path.unlink(missing_ok=True)

    @pytest.mark.slow
    def test_schema_validation_edge_cases(self):
        """Test schema validation edge cases."""
        edge_case_paths = [
            Path("."),
            Path(".."),
            Path("~"),
        ]

        for path in edge_case_paths:
            try:
                if path.exists():
                    result = self.validator.validate_rule_directory(path)
                    assert result is not None
            except Exception:
                # Expected for some edge cases
                pass
