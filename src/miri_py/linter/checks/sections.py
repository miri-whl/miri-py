"""Re-export shim: `sections` moved to miri_framework (Stage B2).

Existing dotted paths keep working; new code imports from
miri_framework.sections directly.
"""

from miri_framework.sections import SectionScore as SectionScore
from miri_framework.sections import section_scores as section_scores
