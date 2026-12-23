"""Native rules for the cli family: checks the expectation grammar can't say.

`cli.invoke` asserts what one invocation prints. Some checks ask more: a
condition settled from the document before anything is judged, a rule
over every command and subcommand, a comparison across two runs, or a
fetch of what the document points at. Those are written here, one module
per subject, and bound from the rule files under `policy/rules/cli/` by
`native`, as the wheel family's are. Each receives the subject as its
context, so it reads `--describe` once per run like every other cli rule.
"""

from __future__ import annotations

from .advisories import check_security_urgency
from .changelog import check_changelog_since
from .composition import check_composition_legible
from .describe import check_model_use_declared
from .identity import (
    check_advisory_sources,
    check_private_source,
    check_successor_named,
    check_support_block,
)
from .updates import (
    check_offline_degradation,
    check_passive_by_default,
    check_update_shape,
)

__all__ = [
    "check_advisory_sources",
    "check_changelog_since",
    "check_offline_degradation",
    "check_passive_by_default",
    "check_security_urgency",
    "check_update_shape",
    "check_composition_legible",
    "check_model_use_declared",
    "check_private_source",
    "check_successor_named",
    "check_support_block",
]
