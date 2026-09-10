"""
Factory for creating scoring method instances with predefined configurations.

Provides convenient access to industry-standard scoring configurations
and allows for custom method registration.
"""

from collections.abc import Callable
from typing import Final

from ...constants.mappings import Descriptions
from .base import (
    NoSettings,
    ScoringConfig,
    ScoringMethod,
    ScoringMethodName,
    ScoringPreset,
)
from .methods import (
    ExponentialDecaySystem,
    RiskWeightedComposite,
    TieredPenaltySystem,
    WeightedLinearDeduction,
)
from .settings import (
    ExponentialDecaySettings,
    FrequencyWeights,
    RiskWeightedSettings,
    SettingValue,
    SeverityWeights,
    TieredPenaltySettings,
    WeightedLinearSettings,
)

# The shipped defaults, as models rather than string-keyed dicts.
# `SeverityWeights` and `FrequencyWeights` already declare exactly these
# fields — five and three — so each of these was the same shape written
# out a second time, keyed by strings that had to match the model's
# field names with nothing checking that they did.

# One violation of each severity deducts this much.
DEFAULT_LINEAR_WEIGHTS: Final[SeverityWeights] = SeverityWeights(
    low=0.5,  # Level 1 (LOW)
    minor=1.5,  # Level 2
    medium=4.0,  # Level 3 (MEDIUM)
    high=10.0,  # Level 4
    critical=25.0,  # Level 5 (CRITICAL)
)

# How sharply the exponential method decays.
DEFAULT_SENSITIVITY_FACTOR: Final[float] = 0.05

# What the first violation of each severity costs.
DEFAULT_BASE_WEIGHTS: Final[SeverityWeights] = SeverityWeights(
    low=0.5, minor=1.0, medium=3.0, high=8.0, critical=15.0
)

# What each further violation of a severity multiplies by.
DEFAULT_ESCALATION_FACTORS: Final[SeverityWeights] = SeverityWeights(
    low=1.1, minor=1.2, medium=1.3, high=1.4, critical=1.5
)

# The most any one severity may deduct.
DEFAULT_CAPS: Final[SeverityWeights] = SeverityWeights(
    low=10.0, minor=15.0, medium=25.0, high=40.0, critical=60.0
)

# The risk at which the composite score is halved.
DEFAULT_RISK_THRESHOLD: Final[float] = 100.0

# How recurrence multiplies a violation's risk.
DEFAULT_FREQUENCY_WEIGHTS: Final[FrequencyWeights] = FrequencyWeights(
    one_time=1.0, recurring=1.5, systemic=2.0
)


class ScoringFactory:
    """Factory for creating and managing scoring methods."""

    # Registry of available scoring methods
    _methods: dict[str, type[ScoringMethod]] = {
        ScoringMethodName.WEIGHTED_LINEAR: WeightedLinearDeduction,
        ScoringMethodName.EXPONENTIAL_DECAY: ExponentialDecaySystem,
        ScoringMethodName.TIERED_PENALTY: TieredPenaltySystem,
        ScoringMethodName.RISK_WEIGHTED: RiskWeightedComposite,
    }

    # Predefined configurations for common use cases
    _preset_configs: dict[str, ScoringConfig] = {}

    @classmethod
    def register_method(cls, name: str, method_class: type[ScoringMethod]) -> None:
        """Register a custom scoring method.

        Args:
            name: Unique identifier for the method
            method_class: ScoringMethod subclass
        """
        cls._methods[name] = method_class

    @classmethod
    def get_available_methods(cls) -> Descriptions:
        """Every registered method, by the name it calls itself.

        The temporary config this built carried no settings at all, and
        every shipped method needs some — so `get_method_info()` raised
        for all four, the bare `except Exception` swallowed it, and the
        answer was always the title-cased registry key. "Weighted
        Linear" where the method calls itself "Weighted Linear
        Deduction", and so for the other three: the `try` block could
        never succeed. Asking for a method's default configuration is
        what makes the question answerable.

        Returns:
            Registry key to the method's own name, falling back to the
            title-cased key for a registered method that cannot be
            configured from its defaults.
        """
        descriptions: dict[str, str] = {}
        for name, method_class in cls._methods.items():
            try:
                method = method_class(cls._get_default_config(name))
                descriptions[name] = method.get_method_info().name
            except (ValueError, TypeError):
                descriptions[name] = name.replace("_", " ").title()

        return descriptions

    @classmethod
    def create_method(
        cls,
        method_name: str,
        config: ScoringConfig | None = None,
        **kwargs: SettingValue,
    ) -> ScoringMethod:
        """Create a scoring method instance.

        Args:
            method_name: Name of the scoring method
            config: Optional custom configuration
            **kwargs: Configuration parameters (used if config not provided)

        Returns:
            Configured scoring method instance

        Raises:
            ValueError: If method name is not recognized
        """
        if method_name not in cls._methods:
            available = list(cls._methods.keys())
            raise ValueError(
                f"Unknown scoring method '{method_name}'. Available: {available}"
            )

        method_class = cls._methods[method_name]

        # Use provided config or create from kwargs
        if config is None:
            config = cls._get_default_config(method_name, **kwargs)

        return method_class(config)

    @classmethod
    def is_preset(cls, name: str) -> bool:
        """Whether a name selects one of the shipped presets.

        `report.py` answered this with a literal list of three of the
        nine, so selecting any of the other six — nist_compliance,
        safety_critical and the rest — fell through to `create_method`,
        raised `ValueError` for a name that is not a method, and was
        caught by a fallback that silently scored the package as
        balanced instead.

        Args:
            name: The name a caller selected.

        Returns:
            True when a preset carries that name.
        """
        return name in cls._preset_configs

    @classmethod
    def create_preset(cls, preset_name: str) -> ScoringMethod:
        """Create a scoring method using a predefined preset.

        Args:
            preset_name: Name of the preset configuration

        Returns:
            Configured scoring method instance

        Raises:
            ValueError: If preset name is not recognized
        """
        if preset_name not in cls._preset_configs:
            available = list(cls._preset_configs.keys())
            raise ValueError(f"Unknown preset '{preset_name}'. Available: {available}")

        config = cls._preset_configs[preset_name]
        return cls.create_method(config.method_name, config)

    @classmethod
    def _get_default_config(
        cls, method_name: str, **kwargs: SettingValue
    ) -> ScoringConfig:
        """Get default configuration for a method.

        Args:
            method_name: Name of the scoring method
            **kwargs: Override parameters

        Returns:
            Default configuration for the method
        """
        builders: dict[str, Callable[..., ScoringConfig]] = {
            ScoringMethodName.WEIGHTED_LINEAR: cls._get_weighted_linear_config,
            ScoringMethodName.EXPONENTIAL_DECAY: cls._get_exponential_decay_config,
            ScoringMethodName.TIERED_PENALTY: cls._get_tiered_penalty_config,
            ScoringMethodName.RISK_WEIGHTED: cls._get_risk_weighted_config,
        }

        builder = builders.get(method_name)
        if builder is None:
            # A method this factory does not ship gets a config carrying
            # no settings. It used to carry `parameters=kwargs` — raw
            # keyword arguments, unvalidated — and the shipped methods
            # then read that dict with a bare `[]`, so a custom config
            # for a shipped method name failed with `KeyError` deep
            # inside the score calculation instead of at construction.
            # A method that needs settings declares them.
            return ScoringConfig(
                method_name=method_name,
                description=f"Custom {method_name} scoring method",
                parameters=NoSettings(),
            )

        return builder(**kwargs)

    @classmethod
    def _get_weighted_linear_config(cls, **kwargs: SettingValue) -> ScoringConfig:
        """Get default weighted linear deduction configuration.

        The four builders each dumped a typed default to a dict so that
        `methods.py` could read it back by string key. The settings model
        is the thing; it goes in as itself.

        Args:
            **kwargs: Override settings, as a caller supplies them.

        Returns:
            The configuration.

        Raises:
            ValidationError: When an override is not a valid setting. It
                subclasses ValueError.
        """
        return ScoringConfig(
            method_name=ScoringMethodName.WEIGHTED_LINEAR,
            description="Weighted Linear Deduction (Industry Standard)",
            parameters=WeightedLinearSettings.model_validate(
                {"weights": kwargs.get("weights", DEFAULT_LINEAR_WEIGHTS)}
            ),
        )

    @classmethod
    def _get_exponential_decay_config(cls, **kwargs: SettingValue) -> ScoringConfig:
        """Get default exponential decay configuration.

        Args:
            **kwargs: Override settings.

        Returns:
            The configuration.

        Raises:
            ValidationError: When an override is not a valid setting.
        """
        return ScoringConfig(
            method_name=ScoringMethodName.EXPONENTIAL_DECAY,
            description="Exponential Decay System",
            parameters=ExponentialDecaySettings.model_validate(
                {
                    "sensitivity_factor": kwargs.get(
                        "sensitivity_factor", DEFAULT_SENSITIVITY_FACTOR
                    )
                }
            ),
        )

    @classmethod
    def _get_tiered_penalty_config(cls, **kwargs: SettingValue) -> ScoringConfig:
        """Get default tiered penalty configuration.

        Args:
            **kwargs: Override settings.

        Returns:
            The configuration.

        Raises:
            ValidationError: When an override is not a valid setting.
        """
        return ScoringConfig(
            method_name=ScoringMethodName.TIERED_PENALTY,
            description="Tiered Penalty System with Caps",
            parameters=TieredPenaltySettings.model_validate(
                {
                    "base_weights": kwargs.get("base_weights", DEFAULT_BASE_WEIGHTS),
                    "escalation_factors": kwargs.get(
                        "escalation_factors", DEFAULT_ESCALATION_FACTORS
                    ),
                    "caps": kwargs.get("caps", DEFAULT_CAPS),
                }
            ),
        )

    @classmethod
    def _get_risk_weighted_config(cls, **kwargs: SettingValue) -> ScoringConfig:
        """Get default risk-weighted composite configuration.

        Args:
            **kwargs: Override settings.

        Returns:
            The configuration.

        Raises:
            ValidationError: When an override is not a valid setting.
        """
        return ScoringConfig(
            method_name=ScoringMethodName.RISK_WEIGHTED,
            description="Risk-Weighted Composite Score",
            parameters=RiskWeightedSettings.model_validate(
                {
                    "risk_threshold": kwargs.get(
                        "risk_threshold", DEFAULT_RISK_THRESHOLD
                    ),
                    "frequency_weights": kwargs.get(
                        "frequency_weights", DEFAULT_FREQUENCY_WEIGHTS
                    ),
                }
            ),
        )


# Initialize preset configurations. Each weight table was a dict literal
# restating `SeverityWeights`' five field names, or `FrequencyWeights`'
# three, with nothing checking that the spellings matched.
ScoringFactory._preset_configs = {
    # Industry standard presets
    ScoringPreset.NIST_COMPLIANCE: ScoringFactory._get_weighted_linear_config(
        weights=SeverityWeights(
            low=1.0, minor=2.0, medium=5.0, high=12.0, critical=30.0
        )
    ),
    ScoringPreset.ISO27001_AUDIT: ScoringFactory._get_weighted_linear_config(
        weights=SeverityWeights(
            low=0.5, minor=1.5, medium=4.0, high=10.0, critical=25.0
        )
    ),
    ScoringPreset.DEVOPS_MONITORING: ScoringFactory._get_exponential_decay_config(
        sensitivity_factor=0.03
    ),
    ScoringPreset.SRE_DASHBOARD: ScoringFactory._get_exponential_decay_config(
        sensitivity_factor=0.05
    ),
    ScoringPreset.FINANCIAL_RISK: ScoringFactory._get_risk_weighted_config(
        risk_threshold=150.0,
        frequency_weights=FrequencyWeights(one_time=1.0, recurring=2.0, systemic=3.0),
    ),
    ScoringPreset.SAFETY_CRITICAL: ScoringFactory._get_risk_weighted_config(
        risk_threshold=50.0,
        frequency_weights=FrequencyWeights(one_time=1.5, recurring=2.5, systemic=4.0),
    ),
    # Package quality specific presets (more realistic for real-world packages)
    ScoringPreset.PACKAGE_QUALITY_STRICT: ScoringFactory._get_weighted_linear_config(
        weights=SeverityWeights(
            low=0.5, minor=1.5, medium=4.0, high=10.0, critical=20.0
        )
    ),
    ScoringPreset.PACKAGE_QUALITY_BALANCED: ScoringFactory._get_weighted_linear_config(
        weights=SeverityWeights(low=0.2, minor=0.8, medium=2.0, high=5.0, critical=10.0)
    ),
    ScoringPreset.PACKAGE_QUALITY_LENIENT: ScoringFactory._get_weighted_linear_config(
        weights=SeverityWeights(low=0.1, minor=0.4, medium=1.0, high=2.5, critical=5.0)
    ),
}
