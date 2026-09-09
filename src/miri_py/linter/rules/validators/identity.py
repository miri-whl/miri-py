"""Who is reporting a finding, resolved once per check.

Forty-two `ValidationIssue` constructions each restated the same four
fields — `rule_code`, `rule_name`, `category`, `severity` — every one read
with `config.get(key, <literal>)`. That is 168 magic-string defaults, and
a check that raises three findings restated its own identity three times.

Two things were wrong with it beyond the repetition.

The `.get` calls answer a question the caller already settled. A rule
declares its code, name, category and severity, and the dispatch passes
all four in `config`; the literal is only reached when a check is invoked
directly. So the check's own identity was being spelled at every
construction site as a fallback for a case that happens in tests.

And a fallback spelled per site is a fallback that can differ per site.
That is exactly how `category` came to be spelled `miri_metadata` at
eleven sites while `RuleCategory` spells it `miri-metadata` — every one
of those raised on construction, and nothing noticed because a sibling
site had it right.

Resolved once, at the top of a check. The literals appear one time each,
where a reader meets them together and can see they belong to the same
check.
"""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from ..models import RuleCategory, RuleSeverity, ValidationIssue
from .config import ValidatorConfig


class CheckIdentity(BaseModel):
    """The four fields every finding from one check shares.

    Attributes:
        rule_code: The code the finding is reported under.
        rule_name: Its human-readable name.
        category: Which layer the finding is routed to.
        severity: How loudly to report, unless a finding overrides it.
    """

    model_config = ConfigDict(frozen=True)

    rule_code: str = Field(default="")
    rule_name: str = Field(default="")
    category: RuleCategory = Field(default=RuleCategory.WHEEL_STRUCTURE)
    severity: RuleSeverity = Field(default=RuleSeverity.WARNING)

    @classmethod
    def resolve(
        cls,
        config: ValidatorConfig,
        *,
        code: str,
        name: str,
        category: RuleCategory,
        severity: RuleSeverity,
    ) -> CheckIdentity:
        """The rule's identity where it supplied one, the check's otherwise.

        Args:
            config: The rule's validator config.
            code: This check's own code, when the rule names none.
            name: This check's own name.
            category: This check's own category.
            severity: This check's own default severity.

        Returns:
            The resolved identity.
        """
        return cls(
            rule_code=config.rule_code or code,
            rule_name=config.rule_name or name,
            category=config.category if config.category is not None else category,
            severity=config.severity if config.severity is not None else severity,
        )

    def issue(
        self,
        message: str,
        *,
        file_path: str,
        context: dict[str, Any] | None = None,
        severity: RuleSeverity | str | None = None,
        line_number: int | None = None,
        column_number: int | None = None,
    ) -> ValidationIssue:
        """One finding reported under this identity.

        Args:
            message: What was found.
            file_path: The artifact the finding is about.
            context: Structured detail for a reader.
            severity: Overrides this check's default, for the checks that
                report at more than one level.
            line_number: Where in the file, when known.
            column_number: Where in the line, when known.

        Returns:
            The finding.
        """
        return ValidationIssue(
            rule_code=self.rule_code,
            rule_name=self.rule_name,
            category=self.category,
            severity=severity if severity is not None else self.severity,
            message=message,
            file_path=file_path,
            line_number=line_number,
            column_number=column_number,
            context=context or {},
        )
