"""
MIRI Linter Scoring System

Provides configurable scoring methodologies for package validation results.
Supports multiple industry-standard scoring approaches with customizable parameters.
"""

from .base import ScoringConfig, ScoringMethod, ViolationCount, ViolationSeverity
from .factory import ScoringFactory
from .methods import (
    ExponentialDecaySystem,
    RiskWeightedComposite,
    TieredPenaltySystem,
    WeightedLinearDeduction,
)

__all__ = [
    "ScoringMethod",
    "ScoringConfig",
    "ViolationSeverity",
    "ViolationCount",
    "WeightedLinearDeduction",
    "ExponentialDecaySystem",
    "TieredPenaltySystem",
    "RiskWeightedComposite",
    "ScoringFactory",
]
