"""What the rule engine requires of a validator.

`RuleExecutor._get_validator` was declared to return `Any`. It resolves
a class by the dotted path a rule definition names, instantiates it, and
calls `.validate(...)` on it — so the one place in this package that
loads code by name had no idea what it had loaded, and a class that did
not implement the interface failed at the call rather than at the load,
inside a deliberately broad `except` that reported the failure as a
finding against the rule.

The four shipped validators already implement exactly this. Declaring it
means a fifth one that does not is refused when it is loaded, and named.
"""

from __future__ import annotations

from pathlib import Path
from typing import Protocol, runtime_checkable

from ...models.results import PackageInfo
from ..models import ValidationIssue
from .config import ValidatorConfig


@runtime_checkable
class RuleValidator(Protocol):
    """A class a rule definition can name in `validator_class`."""

    def validate(
        self,
        package_path: Path,
        package_info: PackageInfo,
        config: ValidatorConfig | None = None,
    ) -> list[ValidationIssue]:
        """Check one package against this validator's rule.

        Args:
            package_path: The package being validated.
            package_info: What is known about it.
            config: The rule's configuration.

        Returns:
            One finding per problem, empty when there are none.
        """
        ...
