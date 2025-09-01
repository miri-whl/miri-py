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
ERROR_INVALID_TOML: Final[str] = "Invalid TOML format in file: {path}"
ERROR_INVALID_YAML: Final[str] = "Invalid YAML format in file: {path}"
ERROR_SCHEMA_VALIDATION: Final[str] = "Schema validation failed: {details}"
ERROR_MISSING_REQUIRED_FIELD: Final[str] = "Missing required field: {field}"
ERROR_INVALID_FIELD_VALUE: Final[str] = "Invalid value for field '{field}': {value}"
ERROR_INVALID_PYTHON_VERSION: Final[str] = "Unsupported Python version: {version}"
ERROR_PACKAGE_NOT_FOUND: Final[str] = "Package not found: {package}"
ERROR_PERMISSION_DENIED: Final[str] = "Permission denied: {path}"
ERROR_INVALID_PROJECT_STRUCTURE: Final[str] = "Invalid project structure: {details}"
ERROR_TEMPLATE_NOT_FOUND: Final[str] = "Template not found: {template}"
ERROR_GENERATION_FAILED: Final[str] = "Metadata generation failed: {details}"
ERROR_BUILD_FAILED: Final[str] = "Build process failed: {details}"
ERROR_VALIDATION_FAILED: Final[str] = "Validation failed: {details}"
ERROR_CONFIGURATION_INVALID: Final[str] = "Invalid configuration: {details}"
ERROR_SCHEMA_LOAD_FAILED: Final[str] = "Failed to load schema: {schema}"
ERROR_AST_PARSE_FAILED: Final[str] = "Failed to parse Python file: {file}"
ERROR_DOCSTRING_PARSE_FAILED: Final[str] = "Failed to parse docstring: {details}"

# Warning Messages
WARNING_DEPRECATED_FEATURE: Final[str] = "Feature is deprecated: {feature}"
WARNING_LOW_COVERAGE: Final[str] = "Test coverage below threshold: {coverage}%"
WARNING_MISSING_OPTIONAL: Final[str] = "Optional field missing: {field}"
WARNING_OUTDATED_SCHEMA: Final[str] = "Schema version is outdated: {version}"
WARNING_LARGE_FILE: Final[str] = "File is unusually large: {file} ({size})"
WARNING_NO_EXAMPLES: Final[str] = "No examples found in: {location}"
WARNING_NO_TESTS: Final[str] = "No test files found in: {location}"
WARNING_INCOMPLETE_METADATA: Final[str] = "Metadata is incomplete: {details}"

# Success Messages
SUCCESS_VALIDATION_PASSED: Final[str] = "Validation completed successfully"
SUCCESS_METADATA_GENERATED: Final[str] = "Metadata generated successfully"
SUCCESS_PROJECT_INITIALIZED: Final[str] = "Project initialized successfully"
SUCCESS_BUILD_COMPLETED: Final[str] = "Build completed successfully"
SUCCESS_SCHEMA_LOADED: Final[str] = "Schema loaded successfully: {schema}"
SUCCESS_TEMPLATE_APPLIED: Final[str] = "Template applied successfully: {template}"
SUCCESS_FILES_PROCESSED: Final[str] = "Processed {count} files successfully"

# Info Messages
INFO_PROCESSING_FILE: Final[str] = "Processing file: {file}"
INFO_ANALYZING_PACKAGE: Final[str] = "Analyzing package: {package}"
INFO_GENERATING_METADATA: Final[str] = "Generating metadata for: {target}"
INFO_VALIDATING_SCHEMA: Final[str] = "Validating against schema: {schema}"
INFO_LOADING_TEMPLATE: Final[str] = "Loading template: {template}"
INFO_SCANNING_DIRECTORY: Final[str] = "Scanning directory: {directory}"
INFO_FOUND_FILES: Final[str] = "Found {count} files to process"

# Progress Messages
PROGRESS_INITIALIZING: Final[str] = "Initializing..."
PROGRESS_LOADING_SCHEMAS: Final[str] = "Loading schemas..."
PROGRESS_ANALYZING_CODE: Final[str] = "Analyzing code..."
PROGRESS_EXTRACTING_METADATA: Final[str] = "Extracting metadata..."
PROGRESS_GENERATING_FILES: Final[str] = "Generating files..."
PROGRESS_VALIDATING_OUTPUT: Final[str] = "Validating output..."
PROGRESS_FINALIZING: Final[str] = "Finalizing..."

# Suggestion Messages
SUGGESTION_ADD_FIELD: Final[str] = "Consider adding field: {field}"
SUGGESTION_UPDATE_VERSION: Final[str] = "Consider updating version to: {version}"
SUGGESTION_ADD_EXAMPLES: Final[str] = "Consider adding usage examples"
SUGGESTION_ADD_TESTS: Final[str] = "Consider adding test files"
SUGGESTION_IMPROVE_DOCS: Final[str] = "Consider improving documentation"
SUGGESTION_ADD_LICENSE: Final[str] = "Consider adding a license file"
SUGGESTION_USE_TEMPLATE: Final[str] = "Consider using template: {template}"
