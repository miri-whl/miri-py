"""miri-framework: the MIRI check engine, ecosystem-agnostic.

Phase 0.6 Stage B2. This package is the driver every Python miri-* tool
shares: registry and rule loading, the operator kernel, the scorer, the
report emitters. It knows nothing about wheels, Go modules or crates —
artifacts reach it only through the ArtifactContext protocol, and family
wiring (where definitions, rules and schemas live) arrives only through
configuration.

Two rules hold, both guarded in CI:

1. **This package never imports `miri_py`.** The allowed direction is
   product → framework, only. (import-direction audit)
2. **This package spells no check id.** Ids live in family data the
   configuration points at. (check-id audit, pinned at zero here)

It ships inside the miri-py wheel today and leaves for its own
repository (`miri-whl/miri-framework`) the day a second Python consumer
starts — Stage F of the plan.
"""

from __future__ import annotations

# MIRI discovery APIs (generated)
from ._miri import (  # noqa: F401,E402
    get_agent_metadata,
    get_docs_dir,
    get_examples_dir,
    get_templates_dir,
    get_usage_guide,
    list_examples,
    show_quickstart,
)
