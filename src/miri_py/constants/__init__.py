"""Constants package for centralized access to all constants.

Provides organized access to constants grouped by domain.
Import specific constants from submodules for clarity, or commonly
used constants directly from this package.
"""

# Import all submodules for qualified access
from . import cli, config, errors, files, metadata, validation

# Re-export commonly used constants
from .errors import ExitCode
from .files import FILE_EXT_JSON, FILE_EXT_PY, FILE_EXT_TOML, FILE_PYPROJECT_TOML
from .metadata import (
    FIELD_DESCRIPTION,
    FIELD_NAME,
    MIRI_API_GRAPH_FILE,
    MIRI_MANIFEST_FILE,
    MIRI_MIGRATION_FILE,
    MIRI_PATTERNS_FILE,
)
