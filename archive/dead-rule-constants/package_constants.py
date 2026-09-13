"""Removed 2026-09-12 from src/miri_py/constants/.

See README.md in this directory.
"""

# From src/miri_py/constants/cli.py

# Command Names
CLI_COMMAND_INIT: Final[str] = "init"

CLI_COMMAND_VALIDATE: Final[str] = "validate"

CLI_COMMAND_GENERATE: Final[str] = "generate"

CLI_COMMAND_LINT: Final[str] = "lint"

CLI_COMMAND_CHECK: Final[str] = "check"

CLI_COMMAND_BUILD: Final[str] = "build"

CLI_COMMAND_SERVE: Final[str] = "serve"

# Option Flags (Long Form)
CLI_OPTION_VERBOSE: Final[str] = "--verbose"

CLI_OPTION_QUIET: Final[str] = "--quiet"

CLI_OPTION_VERSION: Final[str] = "--version"

CLI_OPTION_FORCE: Final[str] = "--force"

CLI_OPTION_STRICT: Final[str] = "--strict"

CLI_OPTION_OUTPUT: Final[str] = "--output"

CLI_OPTION_OUTPUT_DIR: Final[str] = "--output-dir"

CLI_OPTION_PROJECT_PATH: Final[str] = "--project-path"

CLI_OPTION_PACKAGE_NAME: Final[str] = "--package-name"

CLI_OPTION_TEMPLATE: Final[str] = "--template"

CLI_OPTION_COMPLIANCE_LEVEL: Final[str] = "--compliance-level"

CLI_OPTION_FIX_AUTO: Final[str] = "--fix-auto"

CLI_OPTION_METADATA_ONLY: Final[str] = "--metadata-only"

CLI_OPTION_SCHEMAS_ONLY: Final[str] = "--schemas-only"

CLI_OPTION_EXAMPLES_ONLY: Final[str] = "--examples-only"

CLI_OPTION_MANIFEST_ONLY: Final[str] = "--manifest-only"

CLI_OPTION_PATTERNS_ONLY: Final[str] = "--patterns-only"

CLI_OPTION_FROM_TESTS: Final[str] = "--from-tests"

CLI_OPTION_INCLUDE_API_GRAPH: Final[str] = "--include-api-graph"

CLI_OPTION_ANALYZE_COMPLEXITY: Final[str] = "--analyze-complexity"

CLI_OPTION_SUMMARY: Final[str] = "--summary"

CLI_OPTION_CI: Final[str] = "--ci"

CLI_OPTION_WHEEL_ONLY: Final[str] = "--wheel-only"

CLI_OPTION_VALIDATE_FIRST: Final[str] = "--validate-first"

CLI_OPTION_PORT: Final[str] = "--port"

CLI_OPTION_WATCH: Final[str] = "--watch"

# Option Short Forms
CLI_SHORT_VERBOSE: Final[str] = "-v"

CLI_SHORT_QUIET: Final[str] = "-q"

# Help Option Names
CLI_HELP_OPTION_NAMES: Final[list[str]] = [CLI_SHORT_HELP, CLI_OPTION_HELP]

# CLI Program Names
CLI_PROG_NAME: Final[str] = "miri"

CLI_PROG_NAME_FULL: Final[str] = "miri-py"

# CLI Version
CLI_VERSION: Final[str] = "0.1.0"

# Context Keys
CLI_CONTEXT_VERBOSE: Final[str] = "verbose"

CLI_CONTEXT_QUIET: Final[str] = "quiet"

CLI_CONTEXT_CONSOLE: Final[str] = "CONSOLE"

CLI_TEMPLATE_ADVANCED: Final[str] = InitTemplate.ADVANCED.value

CLI_TEMPLATE_SDK: Final[str] = InitTemplate.SDK.value

CLI_OUTPUT_JSON: Final[str] = "json"

# Compliance Levels
CLI_COMPLIANCE_MINIMAL: Final[str] = "minimal"

CLI_COMPLIANCE_FULL: Final[str] = "full"

# Default Values
DEFAULT_PORT: Final[int] = 8080

DEFAULT_TEMPLATE: Final[str] = CLI_TEMPLATE_BASIC

DEFAULT_COMPLIANCE_LEVEL: Final[str] = CLI_COMPLIANCE_PARTIAL

DEFAULT_OUTPUT_FORMAT: Final[str] = CLI_OUTPUT_TEXT


# From src/miri_py/constants/config.py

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

DEFAULT_VERBOSE: Final[bool] = False

DEFAULT_QUIET: Final[bool] = False

# Default Paths
DEFAULT_CONFIG_FILE: Final[Path] = Path("pyproject.toml")

DEFAULT_TEMPLATE_DIR: Final[Path] = Path("templates")

DEFAULT_STRICT_MODE: Final[bool] = False

DEFAULT_INCLUDE_EXAMPLES: Final[bool] = True

DEFAULT_ANALYZE_COMPLEXITY: Final[bool] = False

DEFAULT_GENERATE_API_GRAPH: Final[bool] = False

ENV_PREFIX_UPPER: Final[str] = "MIRI_"

# Configuration File Sections
CONFIG_SECTION_TOOL: Final[str] = "tool"

CONFIG_SECTION_MIRI: Final[str] = "miri"

CONFIG_SECTION_VALIDATION: Final[str] = "validation"

CONFIG_SECTION_GENERATION: Final[str] = "generation"

CONFIG_SECTION_TEMPLATES: Final[str] = "templates"


# From src/miri_py/constants/errors.py

ERROR_INVALID_TOML: Final[str] = "Invalid TOML format in file: {path}"

ERROR_INVALID_YAML: Final[str] = "Invalid YAML format in file: {path}"

ERROR_SCHEMA_VALIDATION: Final[str] = "Schema validation failed: {details}"

ERROR_MISSING_REQUIRED_FIELD: Final[str] = "Missing required field: {field}"

ERROR_INVALID_FIELD_VALUE: Final[str] = "Invalid value for field '{field}': {value}"

ERROR_INVALID_PYTHON_VERSION: Final[str] = "Unsupported Python version: {version}"

ERROR_PERMISSION_DENIED: Final[str] = "Permission denied: {path}"

ERROR_INVALID_PROJECT_STRUCTURE: Final[str] = "Invalid project structure: {details}"

ERROR_TEMPLATE_NOT_FOUND: Final[str] = "Template not found: {template}"

ERROR_GENERATION_FAILED: Final[str] = "Metadata generation failed: {details}"

ERROR_BUILD_FAILED: Final[str] = "Build process failed: {details}"

ERROR_CONFIGURATION_INVALID: Final[str] = "Invalid configuration: {details}"

ERROR_SCHEMA_LOAD_FAILED: Final[str] = "Failed to load schema: {schema}"

ERROR_AST_PARSE_FAILED: Final[str] = "Failed to parse Python file: {file}"

ERROR_DOCSTRING_PARSE_FAILED: Final[str] = "Failed to parse docstring: {details}"

WARNING_LOW_COVERAGE: Final[str] = "Test coverage below threshold: {coverage}%"

WARNING_MISSING_OPTIONAL: Final[str] = "Optional field missing: {field}"

WARNING_OUTDATED_SCHEMA: Final[str] = "Schema version is outdated: {version}"

WARNING_LARGE_FILE: Final[str] = "File is unusually large: {file} ({size})"

WARNING_NO_EXAMPLES: Final[str] = "No examples found in: {location}"

WARNING_NO_TESTS: Final[str] = "No test files found in: {location}"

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


# From src/miri_py/constants/files.py

DIR_SCRIPTS: Final[str] = ProjectDirectory.SCRIPTS

DIR_TOX: Final[str] = ProjectDirectory.TOX

DIR_EGGS: Final[str] = ProjectDirectory.EGGS

FILE_REQUIREMENTS_TXT: Final[str] = "requirements.txt"

FILE_README_MD: Final[str] = "README.md"

FILE_README_RST: Final[str] = "README.rst"

FILE_LICENSE: Final[str] = "LICENSE"

FILE_CHANGELOG_MD: Final[str] = "CHANGELOG.md"

FILE_GITIGNORE: Final[str] = ".gitignore"

FILE_GITATTRIBUTES: Final[str] = ".gitattributes"

FILE_EDITORCONFIG: Final[str] = ".editorconfig"

FILE_PRE_COMMIT_CONFIG: Final[str] = ".pre-commit-config.yaml"

FILE_MAKEFILE: Final[str] = "Makefile"

FILE_DOCKERFILE: Final[str] = "Dockerfile"

FILE_INIT_PY: Final[str] = "__init__.py"

PATTERN_YAML_FILES: Final[str] = "**/*.{yaml,yml}"

PATTERN_TEST_FILES: Final[str] = "**/test_*.py"

PATTERN_INIT_FILES: Final[str] = "**/__init__.py"

PATTERN_EXAMPLE_FILES: Final[str] = "**/example*.py"

PATTERN_SCRIPT_FILES: Final[str] = "**/scripts/*.py"

# Default Paths
DEFAULT_SRC_PATH: Final[Path] = Path(DIR_SRC)

DEFAULT_TESTS_PATH: Final[Path] = Path(DIR_TESTS)

DEFAULT_DOCS_PATH: Final[Path] = Path(DIR_DOCS)

DEFAULT_EXAMPLES_PATH: Final[Path] = Path(DIR_EXAMPLES)

DEFAULT_SCHEMAS_PATH: Final[Path] = Path(DIR_SCHEMAS)

DEFAULT_BUILD_PATH: Final[Path] = Path(DIR_BUILD)

DEFAULT_DIST_PATH: Final[Path] = Path(DIR_DIST)

# Skip Patterns (for file processing)
SKIP_DIRECTORIES: Final[list[str]] = [
    DIR_VENV,
    DIR_GIT,
    DIR_PYTEST_CACHE,
    DIR_MYPY_CACHE,
    DIR_PYCACHE,
    DIR_BUILD,
    DIR_DIST,
    ".tox",
    ".coverage",
    "node_modules",
]

SKIP_FILE_PATTERNS: Final[list[str]] = [
    "*.pyc",
    "*.pyo",
    "*.pyd",
    "*.so",
    "*.egg",
    "*.egg-info",
    ".DS_Store",
    "Thumbs.db",
    "*.tmp",
    "*.temp",
]

# Configuration Files
CONFIG_FILES: Final[list[str]] = [
    FILE_PYPROJECT_TOML,
    FILE_SETUP_PY,
    FILE_SETUP_CFG,
    ".flake8",
    "tox.ini",
    "pytest.ini",
    "mypy.ini",
]


# From src/miri_py/constants/mappings.py

# A count keyed by PEP reference, e.g. "PEP 427". The key set is open:
# it is whatever the loaded rules cite.
PepTally: TypeAlias = dict[str, int]

# A count keyed by violation category name.
CategoryTally: TypeAlias = dict[str, int]

# A count keyed by file extension, e.g. ".json".
ExtensionTally: TypeAlias = dict[str, int]


# From src/miri_py/constants/metadata.py

MIRI_PROMPT_TEMPLATES_FILE: Final[str] = "prompt-templates.md"

FIELD_VERSION: Final[str] = "version"

FIELD_AUTHOR: Final[str] = "author"

FIELD_AUTHORS: Final[str] = "authors"

FIELD_LICENSE: Final[str] = "license"

FIELD_HOMEPAGE: Final[str] = "homepage"

FIELD_REPOSITORY: Final[str] = "repository"

FIELD_KEYWORDS: Final[str] = "keywords"

FIELD_CLASSIFIERS: Final[str] = "classifiers"

FIELD_DEPENDENCIES: Final[str] = "dependencies"

FIELD_CREATED_AT: Final[str] = "created_at"

FIELD_UPDATED_AT: Final[str] = "updated_at"

# Manifest Fields
FIELD_CAPABILITIES: Final[str] = "capabilities"

FIELD_ERROR_HANDLING: Final[str] = "error_handling"

FIELD_COMPATIBILITY: Final[str] = "compatibility"

FIELD_PACKAGE_INFO: Final[str] = "package_info"

FIELD_CATEGORIES: Final[str] = "categories"

FIELD_USE_CASES: Final[str] = "use_cases"

FIELD_INTEGRATION: Final[str] = "integration"

FIELD_TAGS: Final[str] = "tags"

FIELD_ESTIMATED_TIME: Final[str] = "estimated_time"

# Migration Fields
FIELD_FROM_VERSION: Final[str] = "from_version"

FIELD_TO_VERSION: Final[str] = "to_version"

FIELD_BREAKING_CHANGES: Final[str] = "breaking_changes"

FIELD_MIGRATION_STEPS: Final[str] = "migration_steps"

FIELD_CHANGES: Final[str] = "changes"

# Schema Fields
FIELD_SCHEMA: Final[str] = "$schema"

FIELD_SCHEMA_VERSION: Final[str] = "schema_version"

# API Graph Fields
FIELD_NODES: Final[str] = "nodes"

FIELD_EDGES: Final[str] = "edges"

FIELD_MODULES: Final[str] = "modules"

FIELD_METHODS: Final[str] = "methods"

FIELD_IMPORTS: Final[str] = "imports"

FIELD_TITLE: Final[str] = "title"

FIELD_CATEGORY: Final[str] = "category"

FIELD_DIFFICULTY: Final[str] = "difficulty"

FIELD_PREREQUISITES: Final[str] = "prerequisites"


# From src/miri_py/constants/validation.py

# Error Categories
ERROR_CATEGORY_SCHEMA: Final[str] = "schema"

ERROR_CATEGORY_STRUCTURE: Final[str] = "structure"

ERROR_CATEGORY_CONTENT: Final[str] = "content"

ERROR_CATEGORY_FORMAT: Final[str] = "format"

ERROR_CATEGORY_METADATA: Final[str] = "metadata"

ERROR_CATEGORY_EXAMPLES: Final[str] = "examples"

# Validation Thresholds
MIN_COVERAGE_THRESHOLD: Final[float] = 0.5

RECOMMENDED_COVERAGE_THRESHOLD: Final[float] = 0.8

EXCELLENT_COVERAGE_THRESHOLD: Final[float] = 0.95

REQUIRED_FILES: Final[list[str]] = ["pyproject.toml", "README.md"]

OPTIONAL_FILES: Final[list[str]] = ["LICENSE", ".gitignore", "CHANGELOG.md"]

OPTIONAL_METADATA_FIELDS: Final[list[str]] = [
    "author",
    "license",
    "homepage",
    "repository",
]

# The rules `standard_whl` falls back to when no profile applies:
# README, LICENSE and CHANGELOG.
FALLBACK_FILE_RULES: Final[tuple[FileRule, ...]] = (
    FileRule.README,
    FileRule.LICENSE,
    FileRule.CHANGELOG,
)


# Round 1, from cli.py

CLI_OPTION_HELP: Final[str] = "--help"

CLI_SHORT_HELP: Final[str] = "-h"

CLI_TEMPLATE_BASIC: Final[str] = InitTemplate.BASIC.value

# Output Formats
CLI_OUTPUT_TEXT: Final[str] = "text"

CLI_COMPLIANCE_PARTIAL: Final[str] = "partial"


# Round 1, from files.py

DIR_SCHEMAS: Final[str] = ProjectDirectory.SCHEMAS

DIR_DIST: Final[str] = ProjectDirectory.DIST

DIR_VENV: Final[str] = ProjectDirectory.VENV

DIR_GIT: Final[str] = ProjectDirectory.GIT

DIR_PYTEST_CACHE: Final[str] = ProjectDirectory.PYTEST_CACHE

DIR_MYPY_CACHE: Final[str] = ProjectDirectory.MYPY_CACHE

DIR_PYCACHE: Final[str] = ProjectDirectory.PYCACHE

FILE_SETUP_PY: Final[str] = "setup.py"

FILE_SETUP_CFG: Final[str] = "setup.cfg"


# The five VALIDATION_LAYER_* log labels, derivable from
# ValidationLayer.attribute and now ValidationLayer.log_name().

# Validation Layers
VALIDATION_LAYER_EXTERNAL_TOOLS: Final[str] = "external_tools"

VALIDATION_LAYER_STANDARD: Final[str] = "standard_whl"

VALIDATION_LAYER_MIRI: Final[str] = "miri_compliance"

VALIDATION_LAYER_QUALITY: Final[str] = "quality_assessment"

VALIDATION_LAYER_BEST_PRACTICES: Final[str] = "best_practices"
