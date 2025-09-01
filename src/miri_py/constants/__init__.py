"""Constants package for centralized access to all constants.

Provides organized access to constants grouped by domain.
Import specific constants from submodules for clarity, or commonly
used constants directly from this package.
"""

# Import all submodules for qualified access
from . import cli, config, errors, files, metadata, validation

# Re-export commonly used constants
from .cli import (
    CLI_COMMAND_BUILD,
    CLI_COMMAND_CHECK,
    CLI_COMMAND_GENERATE,
    CLI_COMMAND_INIT,
    CLI_COMMAND_SERVE,
    CLI_COMMAND_VALIDATE,
    CLI_OPTION_FORCE,
    CLI_OPTION_HELP,
    CLI_OPTION_QUIET,
    CLI_OPTION_VERBOSE,
)
from .errors import ERROR_FILE_NOT_FOUND, SUCCESS_VALIDATION_PASSED, ExitCode
from .files import FILE_EXT_JSON, FILE_EXT_PY, FILE_EXT_TOML, FILE_PYPROJECT_TOML
from .metadata import (
    FIELD_DESCRIPTION,
    FIELD_NAME,
    FIELD_VERSION,
    MIRI_API_GRAPH_FILE,
    MIRI_MANIFEST_FILE,
    MIRI_MIGRATION_FILE,
    MIRI_PATTERNS_FILE,
)
