"""A check's identity is resolved once, not restated per finding.

Forty-two `ValidationIssue` constructions each spelled the same four
fields — rule_code, rule_name, category, severity — every one as
`config.get(key, <literal>)`. That is 168 magic-string defaults, and a
check raising three findings restated its own identity three times.

Two things were wrong beyond the repetition. The `.get` answers a
question the caller already settled: a rule declares all four and the
dispatch passes them, so the literal is reached only on a direct call.
And a fallback spelled per site can differ per site — which is exactly
how `category` came to read `miri_metadata` at eleven sites while
`RuleCategory` spells it `miri-metadata`. Every one of those raised on
construction, and nothing noticed, because a sibling site had it right.
"""

from __future__ import annotations

import ast
from pathlib import Path

import pytest

from miri_py.linter.rules.models import RuleCategory, RuleSeverity
from miri_py.linter.rules.validators.config import ValidatorConfig
from miri_py.linter.rules.validators.identity import CheckIdentity

VALIDATORS = (
    Path(__file__).resolve().parents[4]
    / "src"
    / "miri_py"
    / "linter"
    / "rules"
    / "validators"
)


class TestResolution:
    """The rule's values where it has them, the check's otherwise."""

    @pytest.mark.unit
    def test_a_rule_that_names_nothing_gets_the_check_s_own_identity(self) -> None:
        identity = CheckIdentity.resolve(
            ValidatorConfig(),
            code="PEP427-030",
            name="Data Directory Structure",
            category=RuleCategory.WHEEL_STRUCTURE,
            severity=RuleSeverity.WARNING,
        )

        assert identity.rule_code == "PEP427-030"
        assert identity.severity is RuleSeverity.WARNING

    @pytest.mark.unit
    def test_the_rule_overrides_every_field(self) -> None:
        """The dispatch passes all four; the literals are the fallback."""
        identity = CheckIdentity.resolve(
            ValidatorConfig(
                rule_code="X-1",
                rule_name="Custom",
                category=RuleCategory.FILE_STRUCTURE,
                severity=RuleSeverity.CRITICAL,
            ),
            code="PEP427-030",
            name="Data Directory Structure",
            category=RuleCategory.WHEEL_STRUCTURE,
            severity=RuleSeverity.WARNING,
        )

        assert identity.rule_code == "X-1"
        assert identity.category is RuleCategory.FILE_STRUCTURE
        assert identity.severity is RuleSeverity.CRITICAL

    @pytest.mark.unit
    def test_an_invalid_category_is_rejected_at_the_boundary(self) -> None:
        """One place to fail instead of forty-two places to raise.

        The underscore spellings raised inside `ValidationIssue`, deep in
        a check, where the dispatch caught the exception and reported no
        findings. It now fails earlier still: `ValidatorConfig` is
        validated where the executor builds it, so a rule definition
        naming a category that does not exist cannot reach a check at
        all.
        """
        from pydantic import ValidationError

        with pytest.raises(ValidationError):
            ValidatorConfig.model_validate({"category": "miri_metadata"})


class TestIssueConstruction:
    """Findings carry the identity without restating it."""

    @pytest.mark.unit
    def test_a_finding_inherits_all_four_fields(self) -> None:
        identity = CheckIdentity.resolve(
            ValidatorConfig(),
            code="C-1",
            name="Named",
            category=RuleCategory.WHEEL_STRUCTURE,
            severity=RuleSeverity.ERROR,
        )

        issue = identity.issue("something", file_path="/w.whl", context={"a": 1})

        assert (issue.rule_code, issue.rule_name) == ("C-1", "Named")
        assert issue.severity == RuleSeverity.ERROR
        assert issue.context == {"a": 1}

    @pytest.mark.unit
    def test_a_finding_may_override_only_its_severity(self) -> None:
        """Some checks report at more than one level from one identity."""
        identity = CheckIdentity.resolve(
            ValidatorConfig(),
            code="C-1",
            name="Named",
            category=RuleCategory.WHEEL_STRUCTURE,
            severity=RuleSeverity.WARNING,
        )

        louder = identity.issue("x", file_path="/w", severity=RuleSeverity.CRITICAL)

        assert louder.severity == RuleSeverity.CRITICAL
        assert louder.rule_code == "C-1"


class TestNoRestatedIdentities:
    """The guardrail. 158 of these existed; 69 remain, and it is loud."""

    @pytest.mark.unit
    def test_the_wheel_checks_resolve_identity_once_per_check(self) -> None:
        """Scoped to the package that was fully converted.

        The other validators still restate some identities; converting
        them needs the per-finding variation untangled first, and a
        guardrail that fails on known-remaining work gets disabled
        rather than fixed.
        """
        offenders: list[str] = []
        for source in (VALIDATORS / "wheel").rglob("*.py"):
            tree = ast.parse(source.read_text(encoding="utf-8"))
            for node in ast.walk(tree):
                if not (
                    isinstance(node, ast.Call)
                    and getattr(node.func, "attr", "") == "get"
                    and node.args
                    and isinstance(node.args[0], ast.Constant)
                ):
                    continue
                if node.args[0].value in {"rule_code", "rule_name", "category"}:
                    offenders.append(
                        f"{source.name}:{node.lineno} {node.args[0].value}"
                    )

        assert offenders == [], (
            "a check restated its identity instead of resolving it once: "
            f"{offenders}"
        )
