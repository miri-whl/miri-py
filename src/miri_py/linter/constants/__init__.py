"""Linter-specific constants package.

Provides organized access to constants used throughout the MIRI linter system.
Import specific constants from submodules for clarity, or commonly
used constants directly from this package.
"""

# Import all submodules for qualified access
from . import files, integrations, messages, scoring, validation
from .files import (
    METADATA_FILENAME,
    PKG_INFO_FILENAME,
)

# Re-export commonly used constants
from .scoring import (
    SCORING_METHOD_BALANCED,
    SCORING_METHOD_PERMISSIVE,
    SCORING_METHOD_STRICT,
)
from .validation import (
    VALIDATION_LAYER_BEST_PRACTICES,
    VALIDATION_LAYER_MIRI,
    VALIDATION_LAYER_QUALITY,
    VALIDATION_LAYER_STANDARD,
)
