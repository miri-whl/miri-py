"""Configuration keys and defaults."""

from typing import Final, List
from pathlib import Path

# Configuration Keys
CONFIG_APP_NAME: Final[str] = "app_name"
CONFIG_DEBUG: Final[str] = "debug"
CONFIG_LOG_LEVEL: Final[str] = "log_level"
CONFIG_VERBOSE: Final[str] = "verbose"
CONFIG_QUIET: Final[str] = "quiet"

# File Path Configuration
CONFIG_CONFIG_FILE: Final[str] = "config_file"
CONFIG_SCHEMA_DIR: Final[str] = "schema_dir"
CONFIG_OUTPUT_DIR: Final[str] = "output_dir"
CONFIG_TEMPLATE_DIR: Final[str] = "template_dir"
CONFIG_CACHE_DIR: Final[str] = "cache_dir"

# Validation Configuration
CONFIG_VALIDATION_LEVEL: Final[str] = "validation_level"
CONFIG_MAX_ERRORS: Final[str] = "max_errors"
CONFIG_TIMEOUT_SECONDS: Final[str] = "timeout_seconds"
CONFIG_STRICT_MODE: Final[str] = "strict_mode"

# Feature Configuration
CONFIG_ENABLE_CACHING: Final[str] = "enable_caching"
CONFIG_AUTO_FIX: Final[str] = "auto_fix"
CONFIG_INCLUDE_EXAMPLES: Final[str] = "include_examples"
CONFIG_ANALYZE_COMPLEXITY: Final[str] = "analyze_complexity"
CONFIG_GENERATE_API_GRAPH: Final[str] = "generate_api_graph"

# Pattern Configuration
CONFIG_IGNORED_PATTERNS: Final[str] = "ignored_patterns"
CONFIG_SKIP_DIRECTORIES: Final[str] = "skip_directories"
CONFIG_INCLUDE_PATTERNS: Final[str] = "include_patterns"

# Default Values
DEFAULT_APP_NAME: Final[str] = "miri-py"
DEFAULT_DEBUG: Final[bool] = False
DEFAULT_LOG_LEVEL: Final[str] = "INFO"
DEFAULT_VERBOSE: Final[bool] = False
DEFAULT_QUIET: Final[bool] = False

# Default Paths
DEFAULT_CONFIG_FILE: Final[Path] = Path("pyproject.toml")
DEFAULT_SCHEMA_DIR: Final[Path] = Path("schemas")
DEFAULT_OUTPUT_DIR: Final[Path] = Path("agent-metadata")
DEFAULT_TEMPLATE_DIR: Final[Path] = Path("templates")
DEFAULT_CACHE_DIR: Final[Path] = Path.home() / ".cache" / "miri-py"

# Default Validation Settings
DEFAULT_VALIDATION_LEVEL: Final[str] = "standard"
DEFAULT_MAX_ERRORS: Final[int] = 10
DEFAULT_TIMEOUT_SECONDS: Final[int] = 30
DEFAULT_STRICT_MODE: Final[bool] = False

# Default Feature Settings
DEFAULT_ENABLE_CACHING: Final[bool] = True
DEFAULT_AUTO_FIX: Final[bool] = False
DEFAULT_INCLUDE_EXAMPLES: Final[bool] = True
DEFAULT_ANALYZE_COMPLEXITY: Final[bool] = False
DEFAULT_GENERATE_API_GRAPH: Final[bool] = False

# Environment Variable Prefixes
ENV_PREFIX: Final[str] = "MIRI_"
ENV_PREFIX_UPPER: Final[str] = "MIRI_"

# Configuration File Sections
CONFIG_SECTION_TOOL: Final[str] = "tool"
CONFIG_SECTION_MIRI: Final[str] = "miri"
CONFIG_SECTION_VALIDATION: Final[str] = "validation"
CONFIG_SECTION_GENERATION: Final[str] = "generation"
CONFIG_SECTION_TEMPLATES: Final[str] = "templates"

# Log Levels
LOG_LEVEL_DEBUG: Final[str] = "DEBUG"
LOG_LEVEL_INFO: Final[str] = "INFO"
LOG_LEVEL_WARNING: Final[str] = "WARNING"
LOG_LEVEL_ERROR: Final[str] = "ERROR"
LOG_LEVEL_CRITICAL: Final[str] = "CRITICAL"

VALID_LOG_LEVELS: Final[List[str]] = [
    LOG_LEVEL_DEBUG,
    LOG_LEVEL_INFO,
    LOG_LEVEL_WARNING,
    LOG_LEVEL_ERROR,
    LOG_LEVEL_CRITICAL,
]
