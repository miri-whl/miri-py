"""Integration tool constants for the MIRI linter."""

from typing import Final

# External Tool Names
TOOL_TWINE: Final[str] = "twine"

# Tool Commands
TWINE_CHECK_COMMAND: Final[str] = "check"


# Tool Configuration
DEFAULT_TOOL_TIMEOUT: Final[int] = 60

# Twine Check Constants
TWINE_CHECK_SUCCESS_PATTERN: Final[str] = "Checking"
