"""Removed 2026-09-12 from src/miri_py/linter/constants/.

See README.md in this directory.
"""

# From src/miri_py/linter/constants/files.py

# MIRI Standard Files
MIRI_MANIFEST_FILENAME: Final[str] = "sdk-manifest.json"

MIRI_PATTERNS_FILENAME: Final[str] = "usage-patterns.json"

MIRI_MIGRATION_FILENAME: Final[str] = "migration-guide.json"

MIRI_API_GRAPH_FILENAME: Final[str] = "api-graph.json"

MIRI_PROMPT_TEMPLATES_FILENAME: Final[str] = "prompt-templates.md"

SETUP_CFG_FILENAME: Final[str] = "setup.cfg"

REQUIREMENTS_TXT_FILENAME: Final[str] = "requirements.txt"

README_MD_FILENAME: Final[str] = "README.md"

README_RST_FILENAME: Final[str] = "README.rst"

LICENSE_FILENAME: Final[str] = "LICENSE"

MANIFEST_IN_FILENAME: Final[str] = "MANIFEST.in"

DIR_METADATA: Final[str] = "metadata"

# Wheel-specific Files and Directories
WHEEL_METADATA_DIR: Final[str] = DistInfoFile.METADATA.value

WHEEL_WHEEL_FILENAME: Final[str] = DistInfoFile.WHEEL.value

WHEEL_TOP_LEVEL_FILENAME: Final[str] = "top_level.txt"

# File Extensions
FILE_EXT_WHL: Final[str] = ".whl"

FILE_EXT_TAR_GZ: Final[str] = ".tar.gz"

FILE_EXT_ZIP: Final[str] = ".zip"

PATTERN_MARKDOWN_FILES: Final[str] = "**/*.md"

PATTERN_WHEEL_FILES: Final[str] = "**/*.whl"

# Archive Modes
ZIP_READ_MODE: Final[str] = "r"

ZIP_WRITE_MODE: Final[str] = "w"


# From src/miri_py/linter/constants/integrations.py

TOOL_PYROMA: Final[str] = "pyroma"

TOOL_PYDISTCHECK: Final[str] = "pydistcheck"

TOOL_CHECK_WHEEL_CONTENTS: Final[str] = "check-wheel-contents"

TOOL_PIP: Final[str] = "pip"

TOOL_WHEEL: Final[str] = "wheel"

TOOL_PYTHON: Final[str] = "python"

PYROMA_COMMAND: Final[str] = "pyroma"

PYDISTCHECK_COMMAND: Final[str] = "pydistcheck"

# Tool Result Keys
RESULT_KEY_PASSED: Final[str] = "passed"

RESULT_KEY_ISSUES: Final[str] = "issues"

RESULT_KEY_SCORE: Final[str] = "score"

RESULT_KEY_OUTPUT: Final[str] = "output"

RESULT_KEY_ERROR: Final[str] = "error"

DEFAULT_ENABLE_EXTERNAL_TOOLS: Final[bool] = True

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


# From src/miri_py/linter/constants/messages.py

# Success Messages
SUCCESS_VALIDATION_COMPLETE: Final[str] = "Validation completed successfully"

SUCCESS_RULES_LOADED: Final[str] = "Rules loaded successfully"

SUCCESS_SCORING_CALCULATED: Final[str] = "Scoring calculated successfully"

ERROR_WHEEL_NOT_FOUND: Final[str] = "Wheel file not found: {path}"

ERROR_INVALID_WHEEL: Final[str] = "Invalid wheel file: {path}"

ERROR_CANNOT_READ_WHEEL: Final[str] = "Cannot read wheel file: {path}"

ERROR_METADATA_NOT_FOUND: Final[str] = "Metadata not found in wheel: {path}"

ERROR_FILE_NOT_READABLE: Final[str] = "File is not readable: {path}"

ERROR_RULE_EXECUTION_FAILED: Final[str] = "Rule execution failed: {rule_code}"

ERROR_SCORING_FAILED: Final[str] = "Scoring calculation failed: {method}"

ERROR_INVALID_PACKAGE_TYPE: Final[str] = "Invalid package type: {package_type}"

ERROR_SCHEMA_VALIDATION_FAILED: Final[str] = "Schema validation failed: {details}"

# Error Messages - Configuration
ERROR_INVALID_SCORING_METHOD: Final[str] = "Invalid scoring method: {method}"

ERROR_INVALID_RULE_CONFIG: Final[str] = "Invalid rule configuration: {rule_code}"

ERROR_MISSING_REQUIRED_CONFIG: Final[str] = "Missing required configuration: {key}"

# Warning Messages
WARNING_RULE_DISABLED: Final[str] = "Rule is disabled: {rule_code}"

WARNING_EXTERNAL_TOOL_UNAVAILABLE: Final[str] = "External tool unavailable: {tool}"

WARNING_LOW_SCORE: Final[str] = "Low quality score: {score}/100"

INFO_LOADING_RULES: Final[str] = "Loading rules from: {path}"

INFO_USING_SCORING_METHOD: Final[str] = "Using scoring method: {method}"

INFO_FOUND_VIOLATIONS: Final[str] = "Found {count} violations"

ERROR_WHEEL_DOWNLOAD_FAILED: Final[str] = "Failed to download wheel: {details}"

# Validation Messages - MIRI Compliance
MIRI_MANIFEST_MISSING: Final[str] = "MIRI manifest file is missing"

MIRI_MANIFEST_INVALID: Final[str] = "MIRI manifest file is invalid: {details}"

MIRI_PATTERNS_MISSING: Final[str] = "MIRI usage patterns file is missing"

MIRI_PATTERNS_INVALID: Final[str] = "MIRI usage patterns file is invalid: {details}"

MIRI_MIGRATION_MISSING: Final[str] = "MIRI migration guide is missing"

MIRI_API_COVERAGE_LOW: Final[str] = "API documentation coverage is low: {coverage}%"

# Validation Messages - Quality Assessment
QUALITY_DOCUMENTATION_MISSING: Final[str] = "Documentation is missing or incomplete"

QUALITY_EXAMPLES_MISSING: Final[str] = "Code examples are missing"

QUALITY_TESTS_MISSING: Final[str] = "Test coverage is insufficient: {coverage}%"

QUALITY_TYPE_HINTS_MISSING: Final[str] = "Type hints are missing or incomplete"

# Validation Messages - Best Practices
BEST_PRACTICE_VERSION_MISSING: Final[str] = "Version information is missing"

BEST_PRACTICE_LICENSE_MISSING: Final[str] = "License information is missing"

BEST_PRACTICE_AUTHOR_MISSING: Final[str] = "Author information is missing"

BEST_PRACTICE_DESCRIPTION_MISSING: Final[str] = "Package description is missing"

BEST_PRACTICE_KEYWORDS_MISSING: Final[str] = "Keywords are missing"

INSTALLATION_DIST_INFO_CORRUPTED: Final[str] = (
    "🚨 RED FLAG: .dist-info directory corrupted - metadata unreadable"
)

INSTALLATION_MANUAL_INSTALL_DETECTED: Final[str] = (
    "⚠️  Manual installation detected - missing standard metadata"
)

INSTALLATION_RECORD_MISSING: Final[str] = (
    "Installation RECORD file missing - cannot verify package integrity"
)

# Integration Tool Messages
INTEGRATION_TWINE_CHECK_FAILED: Final[str] = "Twine check failed: {details}"

INTEGRATION_PYROMA_CHECK_FAILED: Final[str] = "Pyroma check failed: {details}"

INTEGRATION_PYDISTCHECK_FAILED: Final[str] = "PyDistCheck failed: {details}"

INTEGRATION_WHEEL_CONTENTS_CHECK_FAILED: Final[str] = (
    "Wheel contents check failed: {details}"
)

# Rule Messages
RULE_NOT_FOUND: Final[str] = "Rule not found: {rule_code}"

RULE_EXECUTION_SKIPPED: Final[str] = "Rule execution skipped: {rule_code}"

RULE_CONFIG_INVALID: Final[str] = "Invalid rule configuration for: {rule_code}"

# Scoring Messages
SCORING_METHOD_NOT_FOUND: Final[str] = "Scoring method not found: {method}"

SCORING_WEIGHTS_INVALID: Final[str] = "Invalid scoring weights configuration"

SCORING_CALCULATION_ERROR: Final[str] = "Error calculating score: {details}"


# From src/miri_py/linter/constants/scoring.py

# Default Configuration
DEFAULT_SCORING_METHOD: Final[str] = SCORING_METHOD_BALANCED

# Weight Configuration Keys
WEIGHT_KEY_METADATA_COMPLETENESS: Final[str] = "metadata_completeness"

WEIGHT_KEY_SCHEMA_VALIDATION: Final[str] = "schema_validation"

WEIGHT_KEY_API_COVERAGE: Final[str] = "api_coverage"

WEIGHT_KEY_EXAMPLE_QUALITY: Final[str] = "example_quality"

WEIGHT_KEY_CONSISTENCY: Final[str] = "consistency"

WEIGHT_KEY_SECURITY: Final[str] = "security"

WEIGHT_KEY_DOCUMENTATION: Final[str] = "documentation"

WEIGHT_KEY_BEST_PRACTICES: Final[str] = "best_practices"

# Default Weight Values
DEFAULT_WEIGHT_METADATA_COMPLETENESS: Final[float] = 0.30

DEFAULT_WEIGHT_SCHEMA_VALIDATION: Final[float] = 0.25

DEFAULT_WEIGHT_API_COVERAGE: Final[float] = 0.25

DEFAULT_WEIGHT_EXAMPLE_QUALITY: Final[float] = 0.15

DEFAULT_WEIGHT_CONSISTENCY: Final[float] = 0.05
