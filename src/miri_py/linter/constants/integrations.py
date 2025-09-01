"""Integration tool constants for the MIRI linter."""

from typing import Final

# External Tool Names
TOOL_TWINE: Final[str] = "twine"
TOOL_PYROMA: Final[str] = "pyroma"
TOOL_PYDISTCHECK: Final[str] = "pydistcheck"
TOOL_CHECK_WHEEL_CONTENTS: Final[str] = "check-wheel-contents"
TOOL_PIP: Final[str] = "pip"
TOOL_WHEEL: Final[str] = "wheel"
TOOL_PYTHON: Final[str] = "python"

# Tool Commands
TWINE_CHECK_COMMAND: Final[str] = "check"
PYROMA_COMMAND: Final[str] = "pyroma"
PYDISTCHECK_COMMAND: Final[str] = "pydistcheck"

# Tool Result Keys
RESULT_KEY_PASSED: Final[str] = "passed"
RESULT_KEY_ISSUES: Final[str] = "issues"
RESULT_KEY_SCORE: Final[str] = "score"
RESULT_KEY_OUTPUT: Final[str] = "output"
RESULT_KEY_ERROR: Final[str] = "error"

# Tool Configuration
DEFAULT_TOOL_TIMEOUT: Final[int] = 60
DEFAULT_ENABLE_EXTERNAL_TOOLS: Final[bool] = True

# Twine Check Constants
TWINE_CHECK_SUCCESS_PATTERN: Final[str] = "Checking"
TWINE_CHECK_ERROR_PATTERN: Final[str] = "error"
TWINE_CHECK_WARNING_PATTERN: Final[str] = "warning"

# Pyroma Constants
PYROMA_MIN_SCORE: Final[int] = 0
PYROMA_MAX_SCORE: Final[int] = 10
PYROMA_GOOD_SCORE_THRESHOLD: Final[int] = 8

# PyDistCheck Constants
PYDISTCHECK_SUCCESS_EXIT_CODE: Final[int] = 0
PYDISTCHECK_ERROR_EXIT_CODE: Final[int] = 1

# Check-wheel-contents Constants
CHECK_WHEEL_CONTENTS_SUCCESS_EXIT_CODE: Final[int] = 0
CHECK_WHEEL_CONTENTS_ERROR_EXIT_CODE: Final[int] = 1

# Tool Availability Check
TOOL_CHECK_COMMAND: Final[str] = "--version"
TOOL_CHECK_TIMEOUT: Final[int] = 10
