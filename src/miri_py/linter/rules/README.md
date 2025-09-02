# MIRI Linter Rule System

This directory contains the comprehensive rule system for the MIRI Linter, providing validation rules for Python packages across different contexts and standards.

## Directory Structure

```
rules/
├── README.md                    # This overview document
├── README.applies-to.md         # Package type enumeration documentation
├── README.categories.md         # Rule category enumeration documentation
├── README.severities.md         # Severity level enumeration documentation
├── README.tags.md              # Common tags documentation
├── schemas/                     # JSON schemas for rule definitions
├── definitions/                 # Rule definition JSON files
│   ├── pep/                    # PEP-based validation rules
│   ├── category/               # Rules organized by category
│   └── standards/              # Non-PEP standard rules
├── profiles/                   # Validation profiles for specific contexts
├── executor.py                 # Rule execution engine
├── loader.py                   # Rule loading and parsing
├── registry.py                 # Rule registry and filtering
└── profile_loader.py          # Validation profile management
```

## Core Concepts

### Rules
Individual validation checks that can be applied to Python packages. Each rule is defined in JSON format and includes:
- **Code**: Unique identifier (e.g., `PEP566-001`, `FILE-001`)
- **Category**: Logical grouping of rules
- **Severity**: Impact level of violations
- **Applies To**: Package types the rule validates
- **Validator**: Python class that implements the validation logic

### Rule Sets
Collections of related rules, typically organized by:
- **PEP Standards**: Rules implementing specific Python Enhancement Proposals
- **Categories**: Rules grouped by validation concern (files, metadata, etc.)
- **Standards**: Rules for non-PEP industry standards

### Validation Profiles
Curated selections of rules for specific validation contexts:
- **Wheel Standard Compliance**: Essential rules for `.whl` file validation
- **Agent Readiness**: Rules for AI agent discoverability and usage
- **Content Validation**: Rules for package content quality

## Quick Reference

### Package Types (`applies_to`)
- `wheel` - Wheel distribution files (`.whl`)
- `source` - Source distributions and project directories
- `installed` - Installed packages in site-packages

### Rule Categories
- `metadata` - Package metadata validation
- `wheel` - Wheel-specific structure and format
- `files` - Required and recommended files
- `documentation` - Documentation quality and presence
- `security` - Security vulnerability checks
- `quality` - Code and package quality metrics

### Severity Levels
- `critical` - Must be fixed immediately (blocking issues)
- `error` - Should be fixed (compliance violations)
- `warning` - Recommended to fix (best practices)
- `info` - Informational (suggestions for improvement)

## Usage Examples

### Loading Rules for Wheel Validation
```python
from miri_py.linter.rules.constants import APPLIES_TO_WHEEL
from miri_py.linter.rules.registry import RuleRegistry

registry = RuleRegistry()
registry.load_built_in_rules()

# Get all rules that apply to wheel files
wheel_rules = registry.filter_rules(
    applies_to=[APPLIES_TO_WHEEL],
    enabled_only=True
)
```

### Using Validation Profiles
```python
from miri_py.linter.rules.profile_loader import ProfileLoader

profile_loader = ProfileLoader(registry)
profile_loader.load_built_in_profiles()

# Get rules for wheel standard compliance
rules = profile_loader.get_rules_for_profile(
    "Wheel Standard Compliance Profile",
    APPLIES_TO_WHEEL
)
```

### Filtering by Category and Severity
```python
from miri_py.linter.rules.constants import (
    CATEGORY_FILES,
    CATEGORY_METADATA,
    SEVERITY_ERROR
)

critical_rules = registry.filter_rules(
    categories=[CATEGORY_FILES, CATEGORY_METADATA],
    severities=[SEVERITY_ERROR],
    enabled_only=True
)
```

## Adding New Rules

1. **Choose appropriate category and severity**
2. **Define the rule in JSON format** following the schema
3. **Implement the validator class** if it doesn't exist
4. **Add to appropriate rule set file** in `definitions/`
5. **Update validation profiles** if applicable

See individual README files for detailed enum documentation and examples.
