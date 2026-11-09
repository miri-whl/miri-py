"""Linter-specific constants package.

Provides organized access to constants used throughout the MIRI linter system.
Import specific constants from submodules for clarity, or commonly
used constants directly from this package.
"""

# Import all submodules for qualified access
from . import files, integrations, measurement, messages, scoring, validation
from .files import (
    METADATA_FILENAME,
    PKG_INFO_FILENAME,
)
from .measurement import (
    UNMEASURED_DIMENSIONS,
    UNMEASURED_NOTE,
)

# Re-export commonly used constants
from .scoring import (
    SCORING_METHOD_BALANCED,
    SCORING_METHOD_PERMISSIVE,
    SCORING_METHOD_STRICT,
)
