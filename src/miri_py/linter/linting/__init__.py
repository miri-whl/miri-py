"""The two halves of MIRILinter that are about a package, not a report.

`linter/main.py` had grown to 1275 lines holding four unrelated jobs:
working out what an artifact is, running the declarative rules, driving
the six validator layers, and formatting failures. The first two are
self-contained and moved here as mixins; `main.py` keeps orchestration.

They are mixins rather than collaborators because both reach into state
MIRILinter owns — the rule loader and registry — and splitting that
ownership was a larger change than the one being made. Each states the
attributes it depends on in its class docstring.
"""

from .detection import PackageDetection
from .rule_execution import RuleExecution

__all__ = ["PackageDetection", "RuleExecution"]
