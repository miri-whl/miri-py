"""Error messages, codes, and status constants."""

from enum import IntEnum
from typing import Final


# Exit Codes
class ExitCode(IntEnum):
    """Standard exit codes."""

    SUCCESS = 0
    GENERAL_ERROR = 1
    INVALID_USAGE = 2
    FILE_NOT_FOUND = 3
    PERMISSION_DENIED = 4
    VALIDATION_FAILED = 5
    GENERATION_FAILED = 6
    BUILD_FAILED = 7
    SCHEMA_ERROR = 8
    CONFIGURATION_ERROR = 9


# Error Messages
ERROR_FILE_NOT_FOUND: Final[str] = "File not found: {path}"
ERROR_DIRECTORY_NOT_FOUND: Final[str] = "Directory not found: {path}"
ERROR_INVALID_JSON: Final[str] = "Invalid JSON format in file: {path}"
ERROR_PACKAGE_NOT_FOUND: Final[str] = "Package not found: {package}"
ERROR_VALIDATION_FAILED: Final[str] = "Validation failed: {details}"

# Warning Messages
WARNING_DEPRECATED_FEATURE: Final[str] = "Feature is deprecated: {feature}"
WARNING_INCOMPLETE_METADATA: Final[str] = "Metadata is incomplete: {details}"
