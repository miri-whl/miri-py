"""Linter-specific constants package.

Provides organized access to constants used throughout the MIRI linter system.
Import specific constants from submodules for clarity, or commonly
used constants directly from this package.
"""

# Import all submodules for qualified access
from . import files, integrations, messages, rules, scoring, validation
from .files import (
    METADATA_FILENAME,
    MIRI_MANIFEST_FILENAME,
    MIRI_MIGRATION_FILENAME,
    MIRI_PATTERNS_FILENAME,
    PKG_INFO_FILENAME,
)
from .messages import (
    ERROR_INVALID_WHEEL,
    ERROR_WHEEL_NOT_FOUND,
    SUCCESS_VALIDATION_COMPLETE,
)

# Rule system constants
from .rules import (  # Package types; Categories; Severities
    APPLIES_TO_DIST_INFO,
    APPLIES_TO_INSTALLED,
    APPLIES_TO_SOURCE,
    APPLIES_TO_WHEEL,
    CATEGORY_DOCUMENTATION,
    CATEGORY_FILES,
    CATEGORY_METADATA,
    CATEGORY_MIRI_API,
    CATEGORY_MIRI_METADATA,
    CATEGORY_MIRI_PATTERNS,
    CATEGORY_QUALITY,
    CATEGORY_SECURITY,
    CATEGORY_WHEEL,
    SEVERITY_CRITICAL,
    SEVERITY_ERROR,
    SEVERITY_INFO,
    SEVERITY_WARNING,
)

# Re-export commonly used constants
from .scoring import (
    DEFAULT_SCORING_METHOD,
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
