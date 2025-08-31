"""MIRI Linter Rule System.

This module provides a comprehensive, extensible rule-based validation system
similar to professional linting tools like ruff, flake8, and mypy.

The rule system supports:
- JSON-based rule definitions
- Configurable severity levels
- Extensible validation logic
- Detailed error messages with fix suggestions
- Rule categorization and filtering
"""

from .executor import RuleExecutor
from .loader import RuleLoader
from .models import Rule, RuleCategory, RuleSeverity, ValidationIssue
from .registry import RuleRegistry

__all__ = [
    "RuleRegistry",
    "Rule",
    "RuleCategory",
    "RuleSeverity",
    "ValidationIssue",
    "RuleLoader",
    "RuleExecutor",
]
