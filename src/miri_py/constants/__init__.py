"""Constants package for centralized access to all constants.

Provides organized access to constants grouped by domain.
Import specific constants from submodules for clarity, or commonly
used constants directly from this package.
"""

# Re-export commonly used constants
from .cli import (
    CLI_COMMAND_INIT,
    CLI_COMMAND_VALIDATE,
    CLI_COMMAND_GENERATE,
    CLI_COMMAND_CHECK,
    CLI_COMMAND_BUILD,
    CLI_COMMAND_SERVE,
    CLI_OPTION_VERBOSE,
    CLI_OPTION_QUIET,
    CLI_OPTION_HELP,
    CLI_OPTION_FORCE,
)

from .metadata import (
    MIRI_MANIFEST_FILE,
    MIRI_PATTERNS_FILE,
    MIRI_MIGRATION_FILE,
    MIRI_API_GRAPH_FILE,
    FIELD_NAME,
    FIELD_VERSION,
    FIELD_DESCRIPTION,
)

from .files import (
    FILE_EXT_JSON,
    FILE_EXT_TOML,
    FILE_EXT_PY,
    FILE_PYPROJECT_TOML,
)

from .errors import (
    ExitCode,
    ERROR_FILE_NOT_FOUND,
    SUCCESS_VALIDATION_PASSED,
)

# Import all submodules for qualified access
from . import cli
from . import validation
from . import metadata
from . import files
from . import errors
from . import config
