"""Re-export shim: `families` moved to miri_framework (Stage B2).

Existing dotted paths keep working; new code imports from
miri_framework.engine.families directly.
"""

from miri_framework.engine.families import FAMILY_TOTAL_WEIGHT as FAMILY_TOTAL_WEIGHT
from miri_framework.engine.families import (
    REQUIREMENT_LEVEL_MUST as REQUIREMENT_LEVEL_MUST,
)
from miri_framework.engine.families import CheckFamily as CheckFamily
from miri_framework.engine.families import CheckTarget as CheckTarget
from miri_framework.engine.families import checks_for as checks_for
from miri_framework.engine.families import load_family as load_family
