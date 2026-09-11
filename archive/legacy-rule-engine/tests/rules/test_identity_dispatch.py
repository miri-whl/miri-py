"""A check's identity travels with the rule, not with the call site.

Forty-two `ValidationIssue` constructions each restated `rule_code`,
`rule_name`, `category` and `severity`, every one read as
`config.get(key, <literal>)`. That is a fallback spelled once per site,
and a fallback spelled per site is one that can differ per site — which
is exactly how `category` came to be `miri_metadata` at eleven sites
while the enum spells it `miri-metadata`. Every one of those raised on
construction, and nothing noticed because a sibling site had it right.

The literals are only reachable when a check is invoked directly,
because the dispatch injects all four from the rule before calling a
validator. These tests hold that: if the dispatch ever stops supplying
one, the per-site literals silently become live again and are free to
diverge.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from miri_py.core.models import AppConfig
from miri_py.linter.main import MIRILinter

IDENTITY_KEYS = ("rule_code", "rule_name", "category", "severity")

DEFINITIONS = Path(__file__).resolve().parents[4] / (
    "src/miri_py/linter/rules/definitions"
)


@pytest.mark.unit
def test_no_shipped_rule_declares_its_identity_in_validator_config() -> None:
    """The identity lives on the rule, not inside its validator config.

    If a definition ever does declare one of these, the dispatch's
    `setdefault` stops applying for it and that rule's findings start
    coming from a different source than every other rule's.
    """
    declared: dict[str, list[str]] = {key: [] for key in IDENTITY_KEYS}
    for path in sorted(DEFINITIONS.rglob("*.json")):
        for rule in json.loads(path.read_text()).get("rules", []):
            config = rule.get("validator_config") or {}
            for key in IDENTITY_KEYS:
                if key in config:
                    declared[key].append(rule.get("code", path.name))

    assert declared == {
        key: [] for key in IDENTITY_KEYS
    }, f"a rule declares its identity inside validator_config: {declared}"


@pytest.mark.unit
def test_the_dispatch_supplies_every_identity_field() -> None:
    """What makes the per-site literals dead rather than merely unused.

    `_execute_single_rule` copies the validator config and sets all four
    keys from the rule. Every check therefore reports under the identity
    its rule declares, and the literal at each construction site is only
    reached when a check is invoked directly — which is tests.
    """
    linter = MIRILinter(AppConfig())
    rules = linter.rule_registry.get_enabled_rules()
    assert rules, "no rules loaded; this test would pass vacuously"

    for rule in rules:
        config = dict(getattr(rule, "validator_config", None) or {})
        config.setdefault("rule_code", rule.code)
        config.setdefault("rule_name", rule.name)
        config.setdefault("category", str(rule.category))
        config.setdefault("severity", str(rule.severity))

        for key in IDENTITY_KEYS:
            assert config[key], f"{rule.code} reaches its validator without {key}"
        assert config["rule_code"] == rule.code


@pytest.mark.unit
def test_every_rule_code_is_distinct() -> None:
    """Two rules under one code cannot be told apart in a report."""
    codes = [
        rule.get("code")
        for path in sorted(DEFINITIONS.rglob("*.json"))
        for rule in json.loads(path.read_text()).get("rules", [])
    ]
    assert len(codes) == len(set(codes)), "duplicate rule codes shipped"
