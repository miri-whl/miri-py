# Adding Validation Rules to MIRI Linter

This guide explains how to add new validation rules to the MIRI linter system. The MIRI linter uses a professional rule-based system similar to tools like `ruff`, `flake8`, and `mypy`.

## Rule System Overview

The MIRI linter validation system consists of:

- **Rule Definitions**: JSON files defining validation rules
- **Rule Registry**: Central management of all rules
- **Rule Executor**: Coordinates rule execution
- **Validators**: Python classes that implement validation logic

## Rule Structure

Each validation rule is defined as a JSON object with the following structure:

```json
{
  "code": "M001",
  "name": "Missing Required Metadata Field",
  "category": "metadata",
  "severity": "critical",
  "pep_reference": "PEP 566",
  "pep_section": "Required Fields",
  "pep_url": "https://peps.python.org/pep-0566/#fields",
  "standard_reference": "RFC 5322",
  "short_message": "Required metadata field '{field}' is missing",
  "long_message": "Package metadata is missing the required field '{field}'. This field is mandatory according to PEP 566 and must be present for proper package distribution.",
  "fix_message": "Add the '{field}' field to your package metadata in pyproject.toml or setup.py",
  "documentation_url": "https://peps.python.org/pep-0566/#required-fields",
  "validator_class": "miri_py.linter.validators.metadata.RequiredFieldValidator",
  "validator_config": {
    "required_fields": ["Name", "Version", "Metadata-Version"]
  },
  "applies_to": ["wheel", "source", "installed"],
  "enabled": true,
  "configurable": true,
  "auto_fixable": false,
  "tags": ["pep566", "required", "metadata"],
  "related_rules": ["M002", "M003"]
}
```

## Rule Fields Reference

### Required Fields

| Field | Type | Description |
|-------|------|-------------|
| `code` | string | Unique rule identifier (e.g., "M001", "STD042") |
| `name` | string | Human-readable rule name |
| `category` | string | Rule category (see categories below) |
| `severity` | string | Default severity level (critical/error/warning/info/hint) |
| `short_message` | string | Brief issue description |
| `long_message` | string | Detailed issue explanation |
| `validator_class` | string | Python class implementing validation logic |

### PEP and Standards References

| Field | Type | Description |
|-------|------|-------------|
| `pep_reference` | string | PEP number (e.g., "PEP 566", "PEP 427") |
| `pep_section` | string | Specific PEP section name |
| `pep_url` | string | Direct link to PEP section |
| `standard_reference` | string | Other standards (RFC, ISO, etc.) |

### Optional Fields

| Field | Type | Description |
|-------|------|-------------|
| `fix_message` | string | How to fix the issue |
| `documentation_url` | string | Link to additional documentation |
| `validator_config` | object | Configuration for the validator |
| `applies_to` | array | Package types: wheel/source/installed/all |
| `python_versions` | array | Applicable Python versions |
| `enabled` | boolean | Whether rule is enabled by default |
| `configurable` | boolean | Whether rule can be configured |
| `auto_fixable` | boolean | Whether rule can be auto-fixed |
| `tags` | array | Additional tags for filtering |
| `related_rules` | array | Related rule codes |

## Rule Categories

The following categories are available:

| Category | Description |
|----------|-------------|
| `metadata` | PEP 566 metadata compliance |
| `wheel` | PEP 427 wheel format |
| `pyproject` | PEP 621/517/518 pyproject.toml |
| `files` | File layout and standards |
| `security` | Security vulnerabilities |
| `performance` | Performance issues |
| `style` | Code style (PEP 8) |
| `typing` | Type annotations |
| `docs` | Documentation quality |
| `testing` | Test coverage and quality |
| `miri-metadata` | MIRI standard files |
| `miri-api` | API documentation |
| `miri-patterns` | Usage patterns |

## Severity Levels

| Severity | Description | Usage |
|----------|-------------|-------|
| `critical` | Blocks distribution/deployment | Missing LICENSE, corrupted files |
| `error` | Must be fixed | Invalid formats, broken references |
| `warning` | Should be fixed | Missing optional fields, style issues |
| `info` | Informational | Suggestions, best practices |
| `hint` | Style/optimization | Code improvements |

## Directory Structure

Rules are organized in a hierarchical directory structure for better maintainability:

```
src/miri_py/linter/rules/definitions/
├── README.md                    # Directory structure documentation
├── schemas/
│   └── rule-set-v1.json        # JSON Schema for validation
├── pep/                        # Rules organized by PEP
│   ├── pep-427/               # PEP 427: Wheel Format
│   ├── pep-440/               # PEP 440: Version Identification
│   ├── pep-566/               # PEP 566: Core Metadata 2.1
│   ├── pep-621/               # PEP 621: pyproject.toml metadata
│   └── ...
├── category/                   # Rules organized by category
│   ├── security/              # Security-related rules
│   ├── quality/               # Code quality rules
│   ├── files/                 # File structure rules
│   └── miri/                  # MIRI-specific rules
└── standards/                  # Non-PEP standards
    ├── rfc/                   # RFC standards
    ├── spdx/                  # SPDX License standards
    └── pypi/                  # PyPI-specific rules
```

## Rule Naming Convention

Rule codes follow a structured format with prefix and 3-digit number:

- **PEP Rules**: `PEP566-001`, `PEP427-001`, etc. (PEP-specific compliance)
- **Security Rules**: `SEC-001` to `SEC-999` (Security issues)
- **Quality Rules**: `QUAL-001` to `QUAL-999` (Code quality)
- **File Rules**: `FILE-001` to `FILE-999` (File structure and standards)
- **MIRI Rules**: `MIRI-001` to `MIRI-999` (MIRI-specific rules)

## JSON Schema Validation

All rule definition files are validated against a comprehensive JSON schema (`rule-set-v1.json`) to ensure consistency and correctness.

## Creating a New Rule

### Step 1: Define the Rule

Create a JSON rule definition in the appropriate file:

```json
{
  "code": "PEP566-009",
  "name": "Invalid Package Name Format",
  "category": "metadata",
  "severity": "error",
  "pep_reference": "PEP 508",
  "pep_section": "Names",
  "pep_url": "https://peps.python.org/pep-0508/#names",
  "short_message": "Package name '{name}' contains invalid characters",
  "long_message": "The package name '{name}' contains characters not allowed by PEP 508. Package names must contain only letters, numbers, periods, hyphens, and underscores.",
  "fix_message": "Use only letters, numbers, periods, hyphens, and underscores in package names",
  "validator_class": "miri_py.linter.validators.metadata.PackageNameValidator",
  "validator_config": {
    "allow_uppercase": false,
    "max_length": 214
  },
  "applies_to": ["wheel", "source", "installed"],
  "tags": ["pep508", "naming", "format"]
}
```

### Step 2: Implement the Validator

Create a Python class that implements the validation logic:

```python
# src/miri_py/linter/validators/metadata/package_name.py

import re
from pathlib import Path
from typing import Any, Dict, List

from ...rules.models import ValidationIssue


class PackageNameValidator:
    """Validates package name format according to PEP 508."""

    def __init__(self, config: Dict[str, Any]) -> None:
        """Initialize validator with configuration."""
        self.config = config
        self.allow_uppercase = config.get("allow_uppercase", False)
        self.max_length = config.get("max_length", 214)

        # PEP 508 name pattern
        self.name_pattern = re.compile(r"^[a-zA-Z0-9]([a-zA-Z0-9._-]*[a-zA-Z0-9])?$")

    def validate(
        self,
        package_path: Path,
        package_info: Dict[str, Any],
        config: Dict[str, Any]
    ) -> List[ValidationIssue]:
        """Validate package name format.

        Args:
            package_path: Path to package
            package_info: Package information
            config: Validation configuration

        Returns:
            List of validation issues
        """
        issues = []
        package_name = package_info.get("name", "")

        if not package_name:
            return issues  # Handled by required field validator

        # Check length
        if len(package_name) > self.max_length:
            issues.append({
                "message": f"Package name '{package_name}' exceeds maximum length of {self.max_length} characters",
                "context": {"name": package_name, "length": len(package_name)},
                "severity": "error"
            })

        # Check format
        if not self.name_pattern.match(package_name):
            issues.append({
                "message": f"Package name '{package_name}' contains invalid characters",
                "context": {"name": package_name},
                "severity": "error",
                "fix_suggestion": "Use only letters, numbers, periods, hyphens, and underscores"
            })

        # Check case (if configured)
        if not self.allow_uppercase and package_name != package_name.lower():
            issues.append({
                "message": f"Package name '{package_name}' should be lowercase",
                "context": {"name": package_name},
                "severity": "warning",
                "fix_suggestion": f"Use '{package_name.lower()}' instead"
            })

        return issues
```

### Step 3: Add to Rule Set

Add your rule to the appropriate rule set file in the organized directory structure:

- `pep/pep-566/` - PEP 566 metadata rules
- `pep/pep-427/` - PEP 427 wheel rules
- `pep/pep-621/` - PEP 621/517/518 pyproject.toml rules
- `category/security/` - Security rules
- `category/quality/` - Code quality rules
- `category/files/` - File structure rules

### Step 3.1: Validate Rule Definition

Before adding your rule, validate it against the JSON schema:

```bash
# Validate a single rule file
poetry run miri validate-rules path/to/your-rule-file.json

# Validate all rule files
make miri-validate-rules
```

### Step 4: Test the Rule

Create unit tests for your validator:

```python
# tests/unit/linter/validators/metadata/test_package_name.py

import pytest
from pathlib import Path

from miri_py.linter.validators.metadata.package_name import PackageNameValidator


class TestPackageNameValidator:
    """Test package name validation."""

    def test_valid_package_name(self):
        """Test valid package names."""
        validator = PackageNameValidator({"allow_uppercase": False})

        valid_names = [
            "requests",
            "django-rest-framework",
            "my_package",
            "package123",
            "a.b.c"
        ]

        for name in valid_names:
            package_info = {"name": name}
            issues = validator.validate(Path("."), package_info, {})
            assert len(issues) == 0, f"Valid name '{name}' should not have issues"

    def test_invalid_package_name(self):
        """Test invalid package names."""
        validator = PackageNameValidator({"allow_uppercase": False})

        invalid_names = [
            "package with spaces",
            "package@domain.com",
            "package!",
            "-package",
            "package-"
        ]

        for name in invalid_names:
            package_info = {"name": name}
            issues = validator.validate(Path("."), package_info, {})
            assert len(issues) > 0, f"Invalid name '{name}' should have issues"
```

## Rule Organization by PEP

Rules are automatically organized by PEP reference for better developer experience:

```python
from miri_py.linter.rules import RuleRegistry

registry = RuleRegistry()
registry.load_built_in_rules()

# Get all PEP 566 rules
pep566_rules = registry.get_rules_by_pep("PEP 566")

# Get PEP coverage summary
pep_counts = registry.get_rule_count_by_pep()
# Returns: {"PEP 566": 8, "PEP 427": 6, "PEP 440": 2, ...}
```

## Configuration and Customization

Users can customize rules through configuration:

```toml
# pyproject.toml
[tool.miri.lint]
# Disable specific rules
disabled_rules = ["M007", "W008"]

# Override severity levels
[tool.miri.lint.severity_overrides]
M001 = "error"  # Downgrade from critical
S001 = "critical"  # Upgrade from error

# Rule-specific configuration
[tool.miri.lint.rule_configs.M009]
allow_uppercase = true
max_length = 100
```

## Best Practices

### Rule Design
1. **Single Responsibility**: Each rule should check one specific thing
2. **Clear Messages**: Provide actionable error messages with context
3. **PEP References**: Always link to relevant PEP sections
4. **Fix Suggestions**: Include specific guidance on how to resolve issues

### Validator Implementation
1. **Error Handling**: Gracefully handle edge cases and malformed input
2. **Performance**: Avoid expensive operations in validators
3. **Configuration**: Make validators configurable for different use cases
4. **Testing**: Write comprehensive tests covering edge cases

### Documentation
1. **PEP Links**: Always include direct links to relevant PEP sections
2. **Examples**: Provide examples of both valid and invalid cases
3. **Context**: Explain why the rule matters and what problems it prevents

## Rule File Locations

```
src/miri_py/linter/rules/
├── definitions/
│   ├── README.md               # Directory structure guide
│   ├── schemas/
│   │   └── rule-set-v1.json   # JSON Schema for validation
│   ├── pep/                   # PEP-organized rules
│   │   ├── pep-427/          # Wheel format rules
│   │   ├── pep-566/          # Metadata rules
│   │   └── pep-621/          # pyproject.toml rules
│   ├── category/             # Category-organized rules
│   │   ├── security/         # Security rules
│   │   ├── quality/          # Quality rules
│   │   └── files/            # File structure rules
│   └── standards/            # Non-PEP standards
├── models.py                 # Rule data models
├── registry.py               # Rule management
├── loader.py                 # Rule loading with schema validation
├── executor.py               # Rule execution
└── schema_validator.py       # JSON Schema validation utility
```

## Schema Validation

The MIRI linter includes comprehensive JSON schema validation for rule definitions:

### Validation Commands

```bash
# Validate all built-in rules
poetry run miri validate-rules

# Validate specific directory
poetry run miri validate-rules /path/to/custom/rules

# Validate single file
poetry run miri validate-rules my-rule.json

# Show schema version
poetry run miri validate-rules --schema-version

# Makefile target
make miri-validate-rules
```

### Schema Features

- **Comprehensive Validation**: Validates all rule fields, types, and formats
- **PEP Reference Validation**: Ensures PEP references follow correct format
- **Rule Code Format**: Enforces consistent rule code patterns
- **Required Fields**: Validates all mandatory fields are present
- **Enum Validation**: Validates severity levels, categories, and other enums

## Custom Rule Sets

Organizations can create custom rule sets:

```json
{
  "name": "Company Security Rules",
  "description": "Additional security rules for company packages",
  "version": "1.0.0",
  "author": "Security Team",
  "rules": [
    {
      "code": "CORP001",
      "name": "Required Security Contact",
      "category": "security",
      "severity": "error",
      "short_message": "Package must include security contact information",
      "validator_class": "company.validators.SecurityContactValidator",
      "applies_to": ["wheel", "source"]
    }
  ]
}
```

This extensible system allows the MIRI linter to grow and adapt to new standards and requirements while maintaining professional-grade validation capabilities.
