"""
Unit tests for MIRI linter configuration module.

Tests configuration management, scoring method integration,
and global configuration state.
"""

from pathlib import Path
from unittest.mock import Mock, patch

from miri_py.linter.config import LinterConfig, get_config, reset_config, set_config


class TestLinterConfig:
    """Test suite for LinterConfig class."""

    def test_linter_config_defaults(self):
        """Test default configuration values."""
        config = LinterConfig()

        assert config.scoring_method == "package_quality_balanced"
        assert config.enable_external_tools is True
        assert config.strict_mode is False
        assert config.verbose is False
        assert config.quiet is False
        assert config.enable_rules is True
        assert config.rule_directories == []
        assert config.custom_scoring_config is None

    def test_linter_config_custom_values(self):
        """Test configuration with custom values."""
        config = LinterConfig(
            scoring_method="package_quality_strict",
            enable_external_tools=False,
            strict_mode=True,
            verbose=True,
            quiet=False,
            enable_rules=False,
            rule_directories=[Path("/custom/rules")],
            custom_scoring_config={"weight": 0.8},
        )

        assert config.scoring_method == "package_quality_strict"
        assert config.enable_external_tools is False
        assert config.strict_mode is True
        assert config.verbose is True
        assert config.quiet is False
        assert config.enable_rules is False
        assert len(config.rule_directories) == 1
        assert config.custom_scoring_config == {"weight": 0.8}

    def test_get_scoring_method_with_custom_config(self):
        """Test getting scoring method with custom configuration."""
        config = LinterConfig(
            scoring_method="weighted_linear", custom_scoring_config={"weight": 0.9}
        )

        with patch("miri_py.linter.config.ScoringFactory.create_method") as mock_create:
            mock_create.return_value = Mock()

            result = config.get_scoring_method()

            mock_create.assert_called_once_with("weighted_linear", weight=0.9)
            assert result is mock_create.return_value

    def test_get_scoring_method_preset_fallback(self):
        """Test getting scoring method with preset fallback."""
        config = LinterConfig(scoring_method="package_quality_balanced")

        with patch("miri_py.linter.config.ScoringFactory.create_preset") as mock_preset:
            mock_preset.return_value = Mock()

            result = config.get_scoring_method()

            mock_preset.assert_called_once_with("package_quality_balanced")
            assert result is mock_preset.return_value

    def test_get_scoring_method_method_fallback(self):
        """Test getting scoring method when preset fails."""
        config = LinterConfig(scoring_method="unknown_method")

        with (
            patch("miri_py.linter.config.ScoringFactory.create_preset") as mock_preset,
            patch("miri_py.linter.config.ScoringFactory.create_method") as mock_method,
        ):
            mock_preset.side_effect = ValueError("Unknown preset")
            mock_method.return_value = Mock()

            result = config.get_scoring_method()

            mock_preset.assert_called_once_with("unknown_method")
            mock_method.assert_called_once_with("unknown_method")
            # Both being called is not the contract — the fallback
            # having actually supplied the answer is.
            assert result is mock_method.return_value

    def test_get_available_scoring_methods(self):
        """Test getting available scoring methods."""
        config = LinterConfig()

        with patch(
            "miri_py.linter.config.ScoringFactory.get_available_methods"
        ) as mock_methods:
            mock_methods.return_value = {"method1": "Description 1"}

            result = config.get_available_scoring_methods()

            assert "method1" in result
            assert "package_quality_strict" in result
            assert "package_quality_balanced" in result
            assert result["package_quality_strict"] == "Package Quality (Strict)"

    def test_config_extra_fields_allowed(self):
        """Test that extra fields are allowed in configuration."""
        config = LinterConfig(custom_field="custom_value")

        assert hasattr(config, "custom_field")
        assert config.custom_field == "custom_value"


class TestGlobalConfigFunctions:
    """Test suite for global configuration functions."""

    def setup_method(self):
        """Reset global config before each test."""
        reset_config()

    def teardown_method(self):
        """Reset global config after each test."""
        reset_config()

    def test_get_config_default(self):
        """Test getting default global configuration."""
        config = get_config()

        assert isinstance(config, LinterConfig)
        assert config.scoring_method == "package_quality_balanced"

    def test_get_config_cached(self):
        """Test that configuration is cached."""
        config1 = get_config()
        config2 = get_config()

        assert config1 is config2

    def test_set_config(self):
        """Test setting global configuration."""
        custom_config = LinterConfig(scoring_method="custom_method")

        set_config(custom_config)
        retrieved_config = get_config()

        assert retrieved_config is custom_config
        assert retrieved_config.scoring_method == "custom_method"

    def test_reset_config(self):
        """Test resetting configuration to defaults."""
        # Set custom config
        custom_config = LinterConfig(scoring_method="custom_method")
        set_config(custom_config)

        # Reset
        reset_config()

        # Should get new default config
        config = get_config()
        assert config.scoring_method == "package_quality_balanced"

    def test_reset_config_independence(self):
        """Test that reset creates independent config instances."""
        config1 = get_config()
        reset_config()
        config2 = get_config()

        assert config1 is not config2
        assert config1.scoring_method == config2.scoring_method


class TestLinterConfigFields:
    """Test individual configuration fields."""

    def test_scoring_method_field(self):
        """Test scoring method field validation."""
        config = LinterConfig(scoring_method="test_method")
        assert config.scoring_method == "test_method"

    def test_enable_external_tools_field(self):
        """Test enable_external_tools field validation."""
        config = LinterConfig(enable_external_tools=False)
        assert config.enable_external_tools is False

    def test_strict_mode_field(self):
        """Test strict_mode field validation."""
        config = LinterConfig(strict_mode=True)
        assert config.strict_mode is True

    def test_verbose_field(self):
        """Test verbose field validation."""
        config = LinterConfig(verbose=True)
        assert config.verbose is True

    def test_quiet_field(self):
        """Test quiet field validation."""
        config = LinterConfig(quiet=True)
        assert config.quiet is True

    def test_enable_rules_field(self):
        """Test enable_rules field validation."""
        config = LinterConfig(enable_rules=False)
        assert config.enable_rules is False

    def test_rule_directories_field(self):
        """Test rule_directories field validation."""
        dirs = [Path("/dir1"), Path("/dir2")]
        config = LinterConfig(rule_directories=dirs)
        assert config.rule_directories == dirs

    def test_custom_scoring_config_field(self):
        """Test custom_scoring_config field validation."""
        custom_config = {"param1": "value1", "param2": 0.5}
        config = LinterConfig(custom_scoring_config=custom_config)
        assert config.custom_scoring_config == custom_config
