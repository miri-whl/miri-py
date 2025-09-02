"""Message templates and error constants for the MIRI linter."""

from typing import Final

# Success Messages
SUCCESS_VALIDATION_COMPLETE: Final[str] = "Validation completed successfully"
SUCCESS_RULES_LOADED: Final[str] = "Rules loaded successfully"
SUCCESS_SCORING_CALCULATED: Final[str] = "Scoring calculated successfully"

# Error Messages - File Operations
ERROR_PACKAGE_NOT_FOUND: Final[str] = "Package not found: {path}"
ERROR_WHEEL_NOT_FOUND: Final[str] = "Wheel file not found: {path}"
ERROR_INVALID_WHEEL: Final[str] = "Invalid wheel file: {path}"
ERROR_CANNOT_READ_WHEEL: Final[str] = "Cannot read wheel file: {path}"
ERROR_METADATA_NOT_FOUND: Final[str] = "Metadata not found in wheel: {path}"
ERROR_FILE_NOT_READABLE: Final[str] = "File is not readable: {path}"
ERROR_DIRECTORY_NOT_FOUND: Final[str] = "Directory not found: {path}"

# Error Messages - Validation
ERROR_VALIDATION_FAILED: Final[str] = "Validation failed for {package}"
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
WARNING_INCOMPLETE_METADATA: Final[str] = "Incomplete metadata in {file}"
WARNING_LOW_SCORE: Final[str] = "Low quality score: {score}/100"
WARNING_DEPRECATED_FEATURE: Final[str] = "Deprecated feature detected: {feature}"

# Info Messages
INFO_PROCESSING_PACKAGE: Final[str] = "Processing package: {package}"
INFO_RUNNING_VALIDATION_LAYER: Final[str] = "Running validation layer: {layer}"
INFO_LOADING_RULES: Final[str] = "Loading rules from: {path}"
INFO_USING_SCORING_METHOD: Final[str] = "Using scoring method: {method}"
INFO_FOUND_VIOLATIONS: Final[str] = "Found {count} violations"

# Wheel Discovery Messages
INFO_WHEEL_DISCOVERY_START: Final[str] = "Starting wheel discovery for: {path}"
INFO_WHEEL_FOUND_CACHE: Final[str] = "Found wheel in cache: {path}"
INFO_WHEEL_NOT_FOUND: Final[str] = "No wheel found for package: {package}"
INFO_WHEEL_DOWNLOAD_START: Final[str] = "Downloading wheel for {package} v{version}"
INFO_WHEEL_DOWNLOAD_SUCCESS: Final[str] = "Successfully downloaded wheel: {path}"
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

# Installation Validation Messages - RED FLAGS
INSTALLATION_DIST_INFO_MISSING: Final[str] = (
    "🚨 RED FLAG: .dist-info directory missing - indicates improper installation"
)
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
