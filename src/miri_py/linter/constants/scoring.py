"""Re-export shim: scoring presets moved to miri_framework.scoring.presets (C1).

Colocated with the factory at last — the import cycle that forced these
constants to live apart is gone.
"""

from miri_framework.scoring.presets import PRESET_DISPLAY_NAMES as PRESET_DISPLAY_NAMES
from miri_framework.scoring.presets import (
    SCORING_METHOD_BALANCED as SCORING_METHOD_BALANCED,
)
from miri_framework.scoring.presets import (
    SCORING_METHOD_DISPLAY_NAMES as SCORING_METHOD_DISPLAY_NAMES,
)
from miri_framework.scoring.presets import (
    SCORING_METHOD_DOCUMENTATION_FOCUSED as SCORING_METHOD_DOCUMENTATION_FOCUSED,
)
from miri_framework.scoring.presets import (
    SCORING_METHOD_MIRI_COMPLIANCE as SCORING_METHOD_MIRI_COMPLIANCE,
)
from miri_framework.scoring.presets import (
    SCORING_METHOD_PERMISSIVE as SCORING_METHOD_PERMISSIVE,
)
from miri_framework.scoring.presets import (
    SCORING_METHOD_SECURITY_FOCUSED as SCORING_METHOD_SECURITY_FOCUSED,
)
from miri_framework.scoring.presets import (
    SCORING_METHOD_STRICT as SCORING_METHOD_STRICT,
)
from miri_framework.scoring.presets import (
    SCORING_METHODS_IMPLEMENTED as SCORING_METHODS_IMPLEMENTED,
)
