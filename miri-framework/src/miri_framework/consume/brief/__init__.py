"""The reference consumer: one Consumption Map task, honestly reported.

Built by driving the Discovery Contract surface rather than reading files
directly, so the two halves of MIRI compose and the consumer is exercised
through the same wire a third-party surface would speak.

The structure is the map's, not ours. Section 3 defines six tasks, each a
short ordered list of read-steps carrying exactly one delivery vehicle.
That shape is reproduced literally in :data:`TASK_STEPS`, because the
obligations the Consumer Conformance profile scores are stated in terms
of it: a skipped step must be reported with its task, its ordinal, and a
reason from a closed set, which is only expressible if steps are
first-class.

Was one 1212-line module. Split by responsibility:

- `steps`    — the Consumption Map as data, and what this consumer holds
- `draft`    — the brief under construction, the only mutable object here
- `published` — the publisher-authored documents, as models
- `upgrades` — the changelog or migration guide, as one model
- `readers`  — parsing publisher-authored JSON into typed facts
- `builder`  — driving the surface, one read-step at a time

Re-exported here so `miri_py.consume.brief.X` keeps resolving.
"""

from __future__ import annotations

from .builder import BriefBuilder, StepHandler
from .draft import _Draft
from .readers import (
    _read_antipatterns,
    _read_lifecycle,
    _read_test_doubles,
    _read_test_patterns,
    _scan_directives,
)
from .steps import (
    DOCUMENT_FALLBACKS,
    HELD_VEHICLES,
    MAX_VERIFIED_SYMBOLS,
    TASK_STEPS,
    StepAction,
    StepSpec,
)

__all__ = [
    "DOCUMENT_FALLBACKS",
    "HELD_VEHICLES",
    "MAX_VERIFIED_SYMBOLS",
    "TASK_STEPS",
    "BriefBuilder",
    "StepAction",
    "StepHandler",
    "StepSpec",
]
