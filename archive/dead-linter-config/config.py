"""
Configuration management for the MIRI linter.

Provides centralized configuration for scoring methods, validation settings,
and other linter parameters.
"""

from pathlib import Path
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from ..constants.mappings import Descriptions
from .constants.integrations import DEFAULT_ENABLE_EXTERNAL_TOOLS
from .constants.scoring import (
    DEFAULT_SCORING_METHOD,
    PRESET_DISPLAY_NAMES,
    SCORING_METHOD_DISPLAY_NAMES,
    SCORING_METHODS_IMPLEMENTED,
)
from .scoring import ScoringFactory
from .scoring.base import ScoringMethod


class LinterConfig(BaseModel):
    """Configuration for the MIRI linter."""

    # Scoring configuration
    scoring_method: str = Field(
        default=DEFAULT_SCORING_METHOD,
        description="Scoring method to use for calculating overall scores",
    )

    # Validation settings
    enable_external_tools: bool = Field(
        default=DEFAULT_ENABLE_EXTERNAL_TOOLS,
        description="Whether to use external validation tools when available",
    )

    strict_mode: bool = Field(
        default=False, description="Enable strict validation mode"
    )

    # Output settings
    verbose: bool = Field(default=False, description="Enable verbose output")

    quiet: bool = Field(default=False, description="Suppress non-essential output")

    # Rule settings
    enable_rules: bool = Field(default=True, description="Enable rule-based validation")

    rule_directories: list[Path] = Field(
        default_factory=list, description="Additional directories to load rules from"
    )

    # Custom scoring parameters
    custom_scoring_config: dict[str, Any] | None = Field(
        default=None, description="Custom scoring configuration parameters"
    )

    model_config = ConfigDict(extra="allow")

    def get_scoring_method(self) -> ScoringMethod:
        """Get configured scoring method instance.

        Returns:
            Configured scoring method instance
        """
        if self.custom_scoring_config:
            return ScoringFactory.create_method(
                self.scoring_method, **self.custom_scoring_config
            )
        else:
            # Try preset first, then method
            try:
                return ScoringFactory.create_preset(self.scoring_method)
            except ValueError:
                return ScoringFactory.create_method(self.scoring_method)

    def get_available_scoring_methods(self) -> Descriptions:
        """Get available scoring methods and presets.

        Returns:
            Dictionary mapping method names to descriptions
        """
        methods = ScoringFactory.get_available_methods()

        # Only what a caller can actually select. This merged the whole
        # display-name table in, three entries of which — security_focused,
        # documentation_focused and miri_compliance — are implemented
        # nowhere, so the listing advertised methods that raise
        # `ValueError` when chosen.
        presets = {
            name: display
            for name, display in SCORING_METHOD_DISPLAY_NAMES.items()
            if name in SCORING_METHODS_IMPLEMENTED
        }
        presets.update(PRESET_DISPLAY_NAMES)

        return {**methods, **presets}


# Global configuration instance
_config: LinterConfig | None = None


def get_config() -> LinterConfig:
    """Get the global linter configuration.

    Returns:
        Current linter configuration
    """
    global _config
    if _config is None:
        _config = LinterConfig()
    return _config


def set_config(config: LinterConfig) -> None:
    """Set the global linter configuration.

    Args:
        config: New linter configuration
    """
    global _config
    _config = config


def reset_config() -> None:
    """Reset configuration to defaults."""
    global _config
    _config = LinterConfig()
