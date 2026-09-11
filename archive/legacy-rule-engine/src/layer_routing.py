"""Which validation layer records the findings of each rule category.

This was a six-branch `if/elif` chain inside `_integrate_rule_issues`,
matching `category` against twenty-six string literals. `Rule.category`
is a `RuleCategory`, a `StrEnum` with thirteen members, so half of those
literals could never match anything:

    best_practices, changelog, check_wheel_contents, documentation,
    external_tools, maintenance, miri, miri_compatibility, pydistcheck,
    pyroma, quality, twine, versioning

Two whole branches were built out of them — the external-tools branch and
the changelog branch — so neither layer could receive a rule issue at
all. `documentation` was listed twice, in two different branches, and is
not the spelling `RuleCategory.DOCUMENTATION` actually carries (`docs`).
Elsewhere the same vocabulary had already drifted: the router said
`twine` where `validators/external_tools` says `twine_check`, and
`linter/constants/integrations` defines `TOOL_TWINE` that neither used.

The chain also had no terminal `else`. Every member routes today, so
nothing was being dropped, but a new `RuleCategory` member would have
been discarded in silence.

Routing is data here, and `unrouted_categories` lets a test assert the
table covers the enum — so adding a member without routing it fails in
CI rather than losing findings at runtime.
"""

from __future__ import annotations

from enum import StrEnum
from typing import Final

from ..rules.models import RuleCategory


class ValidationLayer(StrEnum):
    """The layer a rule issue is recorded against."""

    STANDARD_WHL = "standard_whl"
    EXTERNAL_TOOLS = "external_tools"
    MIRI_COMPLIANCE = "miri_compliance"
    QUALITY_ASSESSMENT = "quality_assessment"
    BEST_PRACTICES = "best_practices"
    CHANGELOG = "changelog"


# Every `RuleCategory` member, and the layer that records it. Only the
# thirteen real members appear; the thirteen unmatchable literals the
# chain carried are gone.
#
# No category routes to EXTERNAL_TOOLS or CHANGELOG. That is not an
# omission being introduced here — those two branches were already
# unreachable, built entirely from literals that are not members. The
# layers stay in the enum because both are still fed directly by their
# own validators; it is only the rule engine that has nothing to send
# them.
LAYER_FOR_CATEGORY: Final[dict[RuleCategory, ValidationLayer]] = {
    RuleCategory.METADATA: ValidationLayer.STANDARD_WHL,
    RuleCategory.WHEEL_STRUCTURE: ValidationLayer.STANDARD_WHL,
    RuleCategory.PYPROJECT: ValidationLayer.STANDARD_WHL,
    RuleCategory.FILE_STRUCTURE: ValidationLayer.STANDARD_WHL,
    RuleCategory.MIRI_METADATA: ValidationLayer.MIRI_COMPLIANCE,
    RuleCategory.MIRI_API: ValidationLayer.MIRI_COMPLIANCE,
    RuleCategory.MIRI_PATTERNS: ValidationLayer.MIRI_COMPLIANCE,
    RuleCategory.PERFORMANCE: ValidationLayer.QUALITY_ASSESSMENT,
    RuleCategory.STYLE: ValidationLayer.QUALITY_ASSESSMENT,
    RuleCategory.TYPING: ValidationLayer.QUALITY_ASSESSMENT,
    RuleCategory.DOCUMENTATION: ValidationLayer.QUALITY_ASSESSMENT,
    RuleCategory.TESTING: ValidationLayer.QUALITY_ASSESSMENT,
    RuleCategory.SECURITY: ValidationLayer.BEST_PRACTICES,
}

# Layers that never invalidate on their own errors.
#
# Preserved rather than corrected: two of the six layers stopped setting
# `is_valid` when `record_issues` was introduced, and restoring it moves
# published scores. The divergence is named here instead of being spelled
# as a bare keyword argument at each call site.
LAYERS_NOT_INVALIDATED_BY_ERRORS: Final[frozenset[ValidationLayer]] = frozenset(
    {
        ValidationLayer.QUALITY_ASSESSMENT,
        ValidationLayer.BEST_PRACTICES,
    }
)


def layer_for(category: RuleCategory) -> ValidationLayer | None:
    """The layer that records a category's findings.

    Args:
        category: The rule category to route.

    Note:
        `ValidationIssue` sets `use_enum_values=True`, so a category
        read off an issue is a plain `str` at runtime even though the
        field is declared `RuleCategory`. The lookup holds because a
        `StrEnum` key hashes equal to its value, but that is why this
        takes the enum type and still works when handed the string.

    Returns:
        Its layer, or None when nothing routes it — which the caller
        must report rather than pass over, since the alternative is
        losing the findings without a trace.
    """
    return LAYER_FOR_CATEGORY.get(category)


def invalidates_on_error(layer: ValidationLayer) -> bool:
    """Whether a layer's own errors mark it invalid.

    Args:
        layer: The layer recording the issues.

    Returns:
        True unless the layer is one of the two that never invalidated.
    """
    return layer not in LAYERS_NOT_INVALIDATED_BY_ERRORS


def unrouted_categories() -> frozenset[RuleCategory]:
    """Categories the table does not route.

    Returns:
        Every `RuleCategory` member with no layer. Empty is the
        invariant; a test asserts it so a new member cannot be added
        without deciding where its findings go.
    """
    every: set[RuleCategory] = set(RuleCategory)
    routed: set[RuleCategory] = set(LAYER_FOR_CATEGORY)
    return frozenset(every - routed)
