"""Rule system constants for the MIRI linter."""

from typing import Final

# Rule Code Prefixes
RULE_PREFIX_MIRI: Final[str] = "M"
RULE_PREFIX_STANDARD: Final[str] = "STD"
RULE_PREFIX_QUALITY: Final[str] = "Q"
RULE_PREFIX_SECURITY: Final[str] = "S"
RULE_PREFIX_DOCUMENTATION: Final[str] = "D"
RULE_PREFIX_PERFORMANCE: Final[str] = "P"
RULE_PREFIX_COMPATIBILITY: Final[str] = "C"

# Rule Schema Version
RULE_SCHEMA_VERSION: Final[str] = "1.0"

# Rule File Patterns
RULE_FILE_PATTERN: Final[str] = "*.json"
RULE_SCHEMA_FILENAME: Final[str] = "rule-set-v1.json"

# Rule Configuration Keys
RULE_CONFIG_KEY_ENABLED: Final[str] = "enabled"
RULE_CONFIG_KEY_SEVERITY: Final[str] = "severity"
RULE_CONFIG_KEY_PARAMETERS: Final[str] = "parameters"
RULE_CONFIG_KEY_EXCLUDE_PATTERNS: Final[str] = "exclude_patterns"

# Rule Execution Context Keys
CONTEXT_KEY_PACKAGE_PATH: Final[str] = "package_path"
CONTEXT_KEY_PACKAGE_TYPE: Final[str] = "package_type"
CONTEXT_KEY_METADATA: Final[str] = "metadata"
CONTEXT_KEY_CONFIG: Final[str] = "config"

# Rule Validator Classes
VALIDATOR_CLASS_METADATA: Final[str] = "MetadataValidator"
VALIDATOR_CLASS_STRUCTURE: Final[str] = "StructureValidator"
VALIDATOR_CLASS_DOCUMENTATION: Final[str] = "DocumentationValidator"
VALIDATOR_CLASS_SECURITY: Final[str] = "SecurityValidator"
VALIDATOR_CLASS_QUALITY: Final[str] = "QualityValidator"

# Built-in Rule Directories
BUILTIN_RULES_DIR: Final[str] = "rules/definitions"
CATEGORY_RULES_DIR: Final[str] = "category"
MIRI_RULES_DIR: Final[str] = "miri"
STANDARD_RULES_DIR: Final[str] = "standard"

# Rule Loading Settings
DEFAULT_VALIDATE_SCHEMA: Final[bool] = False
DEFAULT_LOAD_BUILTIN_RULES: Final[bool] = True
DEFAULT_RECURSIVE_LOAD: Final[bool] = True

# Rule Execution Settings
DEFAULT_CONTINUE_ON_ERROR: Final[bool] = True
DEFAULT_MAX_VIOLATIONS_PER_RULE: Final[int] = 100
DEFAULT_TIMEOUT_SECONDS: Final[int] = 30

# Package Type Constants (applies_to field)
APPLIES_TO_WHEEL: Final[str] = "wheel"
APPLIES_TO_SOURCE: Final[str] = "source"
APPLIES_TO_INSTALLED: Final[str] = "installed"
APPLIES_TO_DIST_INFO: Final[str] = "dist_info"

# Rule Category Constants
CATEGORY_METADATA: Final[str] = "metadata"
CATEGORY_WHEEL: Final[str] = "wheel"
CATEGORY_PYPROJECT: Final[str] = "pyproject"
CATEGORY_FILE_STRUCTURE: Final[str] = "file_structure"
CATEGORY_FILES: Final[str] = "files"
CATEGORY_SECURITY: Final[str] = "security"
CATEGORY_QUALITY: Final[str] = "quality"
CATEGORY_MIRI_METADATA: Final[str] = "miri_metadata"
CATEGORY_MIRI_API: Final[str] = "miri_api"
CATEGORY_MIRI_PATTERNS: Final[str] = "miri_patterns"
CATEGORY_DEPENDENCIES: Final[str] = "dependencies"
CATEGORY_LICENSING: Final[str] = "licensing"
CATEGORY_DOCUMENTATION: Final[str] = "documentation"

# Rule Severity Constants
SEVERITY_CRITICAL: Final[str] = "critical"
SEVERITY_ERROR: Final[str] = "error"
SEVERITY_WARNING: Final[str] = "warning"
SEVERITY_INFO: Final[str] = "info"
