"""Re-export shim: `families` moved to miri_framework (Stage B2).

Existing dotted paths keep working; new code imports from
miri_framework.families directly.
"""

from miri_framework.families import FAMILY_TOTAL_WEIGHT as FAMILY_TOTAL_WEIGHT
from miri_framework.families import REQUIREMENT_LEVEL_MUST as REQUIREMENT_LEVEL_MUST
from miri_framework.families import CheckFamily as CheckFamily
from miri_framework.families import CheckTarget as CheckTarget
from miri_framework.families import checks_for as checks_for
from miri_framework.families import load_family as load_family
