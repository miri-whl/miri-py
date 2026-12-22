"""Native rules for the cli family: checks the expectation grammar can't say.

`cli.invoke` asserts what one invocation prints. Some checks ask more: a
condition settled from the document before anything is judged, a rule
over every command and subcommand, or a comparison across two runs. Those
are written here, one module per subject, and bound from the rule files
under `policy/rules/cli/` by `native`, as the wheel family's are. Each
receives the subject as its context, so it reads `--describe` once per run
like every other cli rule.
"""

from __future__ import annotations

from .describe import check_model_use_declared

__all__ = ["check_model_use_declared"]
