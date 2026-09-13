"""Removed 2026-09-12, found by resolving imports rather than matching names.

A name-based sweep called every one of these live, because a
*different* constant elsewhere shares the name — both constants
packages declare `DIR_DOCS`, `FILE_EXT_JSON` and a dozen more.

See README.md in this directory.
"""

# From src/miri_py/constants/metadata.py

FIELD_API_INDEX: Final[str] = "api_index"

FIELD_QUICK_REFERENCE: Final[str] = "quick_reference"

FIELD_COMPLEXITY: Final[str] = "complexity"


# From src/miri_py/constants/validation.py

# Metadata Validation
REQUIRED_METADATA_FIELDS: Final[list[str]] = ["name", "version", "description"]


# From src/miri_py/linter/constants/files.py

# Directory Names
DIR_DOCS: Final[str] = "docs"

DIR_SRC: Final[str] = "src"

DIR_TESTS: Final[str] = "tests"

DIR_EXAMPLES: Final[str] = "examples"

WHEEL_RECORD_FILENAME: Final[str] = DistInfoFile.RECORD.value

FILE_EXT_JSON: Final[str] = ".json"

FILE_EXT_TOML: Final[str] = ".toml"

FILE_EXT_YAML: Final[str] = ".yaml"

FILE_EXT_YML: Final[str] = ".yml"

FILE_EXT_MD: Final[str] = ".md"

FILE_EXT_RST: Final[str] = ".rst"

FILE_EXT_TXT: Final[str] = ".txt"

FILE_EXT_PY: Final[str] = ".py"

# Search Patterns
PATTERN_PYTHON_FILES: Final[str] = "**/*.py"

PATTERN_JSON_FILES: Final[str] = "**/*.json"

# Encoding
DEFAULT_ENCODING: Final[str] = "utf-8"


# From src/miri_py/linter/constants/messages.py

ERROR_DIRECTORY_NOT_FOUND: Final[str] = "Directory not found: {path}"

# Error Messages - Validation
ERROR_VALIDATION_FAILED: Final[str] = "Validation failed for {package}"

WARNING_INCOMPLETE_METADATA: Final[str] = "Incomplete metadata in {file}"

WARNING_DEPRECATED_FEATURE: Final[str] = "Deprecated feature detected: {feature}"


# Second resolving pass, from src/miri_py/constants/config.py

VALID_LOG_LEVELS: Final[list[str]] = [
    LOG_LEVEL_DEBUG,
    LOG_LEVEL_INFO,
    LOG_LEVEL_WARNING,
    LOG_LEVEL_ERROR,
    LOG_LEVEL_CRITICAL,
]


# Second resolving pass, from src/miri_py/constants/errors.py

ERROR_DIRECTORY_NOT_FOUND: Final[str] = "Directory not found: {path}"

ERROR_PACKAGE_NOT_FOUND: Final[str] = "Package not found: {package}"

ERROR_VALIDATION_FAILED: Final[str] = "Validation failed: {details}"

# Warning Messages
WARNING_DEPRECATED_FEATURE: Final[str] = "Feature is deprecated: {feature}"

WARNING_INCOMPLETE_METADATA: Final[str] = "Metadata is incomplete: {details}"


# Second resolving pass, from src/miri_py/constants/files.py

FILE_EXT_YAML: Final[str] = ".yaml"

FILE_EXT_YML: Final[str] = ".yml"

FILE_EXT_MD: Final[str] = ".md"

FILE_EXT_TXT: Final[str] = ".txt"

FILE_EXT_RST: Final[str] = ".rst"

# Kept so existing imports keep working. New code uses the enum: these
# are the spellings that went unused while their literals spread.
DIR_SRC: Final[str] = ProjectDirectory.SRC

DIR_TESTS: Final[str] = ProjectDirectory.TESTS

DIR_BUILD: Final[str] = ProjectDirectory.BUILD

# Path Patterns
PATTERN_PYTHON_FILES: Final[str] = "**/*.py"

PATTERN_JSON_FILES: Final[str] = "**/*.json"


# Third pass: the five LOG_LEVEL_* became dead when their only
# reader, VALID_LOG_LEVELS, went. Python's own `logging` module
# defines these names anyway.

# Log Levels
LOG_LEVEL_DEBUG: Final[str] = "DEBUG"

LOG_LEVEL_INFO: Final[str] = "INFO"

LOG_LEVEL_WARNING: Final[str] = "WARNING"

LOG_LEVEL_ERROR: Final[str] = "ERROR"

LOG_LEVEL_CRITICAL: Final[str] = "CRITICAL"
