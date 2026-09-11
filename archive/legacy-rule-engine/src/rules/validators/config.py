"""The configuration a rule hands the validator that executes it.

`Rule.validator_config` is a `dict[str, Any]` read from the rule
definition JSON, and `RuleExecutor._get_rule_config` then writes four
more keys into a copy of it — the rule's code, name, category and
severity, the last two as real enum members rather than the strings the
JSON would carry. That hybrid is why the parameter was typed `Any` and
threaded through fifty-eight signatures across twelve modules without a
single one narrowing what it read.

Nothing checked those reads. `config.get("max_size_mb", 100)` is an
`int` at the call site and whatever the JSON said at runtime; a rule
definition writing `"100"` compares a `str` against an `int`, raises
`TypeError`, and the surrounding `except` in the rule engine reports the
check as passing. The defaults at each call site already declare the
intended type — `""`, `50`, `True`, a tuple of names — so the type was
known everywhere and enforced nowhere.

This models the slice the validators read: the four identity fields by
name, and the per-rule extras through accessors that narrow once, here,
instead of at each site. `extra="allow"` keeps every unknown key a rule
definition supplies.
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Final

from pydantic import BaseModel, ConfigDict, JsonValue

from ..models import Rule, RuleCategory, RuleSeverity

# The per-rule settings a definition may carry. Open rather than a
# StrEnum: a new rule may introduce a setting, and these are
# dictionary keys, which is where this project uses constants.
CHECK_TYPE: Final[str] = "check_type"
CHECK_FILES: Final[str] = "check_files"
REQUIRED_FILE: Final[str] = "required_file"
REQUIRE_FOR_MAJOR_VERSION: Final[str] = "require_for_major_version"
MIN_DOCSTRING_LENGTH: Final[str] = "min_docstring_length"
REQUIRE_EXAMPLES: Final[str] = "require_examples"
MAX_SIZE_MB: Final[str] = "max_size_mb"
WARN_SIZE_MB: Final[str] = "warn_size_mb"
VALID_SUBDIRECTORIES_KEY: Final[str] = "valid_subdirectories"
REQUIRED_SHEBANG_KEY: Final[str] = "required_shebang"
DATA_EXTENSIONS_KEY: Final[str] = "data_extensions"


class ValidatorConfig(BaseModel):
    """What one rule tells its validator.

    Attributes:
        rule_code: The rule's code, written in by the executor.
        rule_name: The rule's name, likewise.
        category: The rule's category, as a member rather than a string.
        severity: The rule's severity, likewise. None where the config
            was built without the executor — a validator constructed
            directly in a test, for instance — in which case the check's
            own default stands.
    """

    model_config = ConfigDict(frozen=True, extra="allow")

    rule_code: str = ""
    rule_name: str = ""
    category: RuleCategory | None = None
    severity: RuleSeverity | None = None

    @classmethod
    def for_rule(
        cls, rule: Rule, overrides: Mapping[str, JsonValue] | None = None
    ) -> ValidatorConfig:
        """The config a rule hands its validator.

        Built in two places that had already diverged.
        `RuleExecutor._get_rule_config` assigned `rule.severity` and
        `rule.category` as enum members; `RuleExecution._run_validator`
        wrote `str(rule.category)` and `str(rule.severity)` instead, and
        used `setdefault` where the executor assigned — so a rule whose
        own `validator_config` named a `rule_code` got the executor's
        code down one path and its own down the other.

        Args:
            rule: The rule being executed.
            overrides: Global rule-config overrides, applied last, which
                is where the executor applied them.

        Returns:
            The validated config.
        """
        # The four identity keys were written as string literals that
        # had to match this model's own field names, with nothing
        # checking that they did — so a renamed field would have been
        # carried as an unknown extra by `extra="allow"` and read back
        # as its default forever. Dumping the identity produces the
        # spellings from the declaration.
        identity = cls(
            rule_code=rule.code,
            rule_name=rule.name,
            severity=rule.severity,
            category=rule.category,
        )
        settings: dict[str, JsonValue] = {
            **rule.validator_config,
            **identity.model_dump(),
            **(overrides or {}),
        }

        return cls.model_validate(settings)

    def _extra(self, key: str) -> JsonValue:
        """One per-rule setting, exactly as the definition supplied it.

        Args:
            key: The setting's name.

        Returns:
            Its value, or None when the rule does not set it.
        """
        extras = self.model_extra
        if extras is None:
            return None
        value = extras.get(key)
        return (
            value if isinstance(value, str | int | float | bool | list | dict) else None
        )

    def text(self, key: str, default: str) -> str:
        """A string setting.

        Args:
            key: The setting's name.
            default: What stands when the rule does not set it, or sets
                it to something that is not a string.

        Returns:
            The setting.
        """
        value = self._extra(key)
        return value if isinstance(value, str) else default

    def number(self, key: str, default: int) -> int:
        """An integer setting.

        A JSON number arrives as `int` or `float`; a float is truncated
        rather than rejected, because every use of these is a size or a
        length compared against a count.

        Args:
            key: The setting's name.
            default: What stands when the rule does not set it usably.

        Returns:
            The setting.
        """
        value = self._extra(key)
        if isinstance(value, bool):
            # `bool` is an `int` in Python, and a rule writing `true`
            # where a size belongs means something went wrong upstream.
            return default
        return int(value) if isinstance(value, int | float) else default

    def flag(self, key: str, default: bool) -> bool:
        """A boolean setting.

        Args:
            key: The setting's name.
            default: What stands when the rule does not set it usably.

        Returns:
            The setting.
        """
        value = self._extra(key)
        return value if isinstance(value, bool) else default

    def strings(self, key: str, default: tuple[str, ...]) -> tuple[str, ...]:
        """A list-of-names setting.

        The call sites wrote `tuple(config.get(key, DEFAULT))`, which
        turns a JSON string into a tuple of its characters rather than
        rejecting it.

        Args:
            key: The setting's name.
            default: What stands when the rule does not set it usably.

        Returns:
            The names, or the default when the rule supplied anything
            that is not a list of strings.
        """
        value = self._names(key)
        return default if value is None else tuple(value)

    def name_set(self, key: str, default: frozenset[str]) -> frozenset[str]:
        """A set-of-names setting, for membership rather than order.

        `tuple(config.get(key, DEFAULT))` at the call site turned a
        `frozenset` default into a tuple, giving up constant-time
        membership on a set that is only ever tested with `in`.

        Args:
            key: The setting's name.
            default: What stands when the rule does not set it usably.

        Returns:
            The names.
        """
        value = self._names(key)
        return default if value is None else frozenset(value)

    def _names(self, key: str) -> list[str] | None:
        """A setting that must be a list of strings.

        Args:
            key: The setting's name.

        Returns:
            The names, or None when the rule supplied anything that
            is not a list of strings — a bare string included, which
            `tuple()` would have split into its characters.
        """
        value = self._extra(key)
        if not isinstance(value, list):
            return None
        if not all(isinstance(item, str) for item in value):
            return None
        return [item for item in value if isinstance(item, str)]
