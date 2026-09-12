"""Configuration keys and defaults."""

from pathlib import Path
from typing import Final

# Default Values
DEFAULT_APP_NAME: Final[str] = "miri-py"
DEFAULT_DEBUG: Final[bool] = False
DEFAULT_LOG_LEVEL: Final[str] = "INFO"

DEFAULT_SCHEMA_DIR: Final[Path] = Path("schemas")
DEFAULT_OUTPUT_DIR: Final[Path] = Path("miri-metadata")
DEFAULT_CACHE_DIR: Final[Path] = Path.home() / ".cache" / "miri-py"

# Default Validation Settings
DEFAULT_VALIDATION_LEVEL: Final[str] = "standard"
DEFAULT_MAX_ERRORS: Final[int] = 10
DEFAULT_TIMEOUT_SECONDS: Final[int] = 30

# Default Feature Settings
DEFAULT_ENABLE_CACHING: Final[bool] = True
DEFAULT_AUTO_FIX: Final[bool] = False

# Environment Variable Prefixes
ENV_PREFIX: Final[str] = "MIRI_"


# Log Levels
LOG_LEVEL_DEBUG: Final[str] = "DEBUG"
LOG_LEVEL_INFO: Final[str] = "INFO"
LOG_LEVEL_WARNING: Final[str] = "WARNING"
LOG_LEVEL_ERROR: Final[str] = "ERROR"
LOG_LEVEL_CRITICAL: Final[str] = "CRITICAL"

VALID_LOG_LEVELS: Final[list[str]] = [
    LOG_LEVEL_DEBUG,
    LOG_LEVEL_INFO,
    LOG_LEVEL_WARNING,
    LOG_LEVEL_ERROR,
    LOG_LEVEL_CRITICAL,
]
