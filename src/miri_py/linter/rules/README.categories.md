# Rule Categories Enumeration

This document defines the rule categories used to organize validation rules in the MIRI linter system.

## Overview

Rule categories provide logical grouping of validation rules, making it easier to:
- Organize and find related rules
- Filter rules for specific validation contexts
- Configure validation profiles
- Generate focused reports

## Category Values

| Value | Constant | Description | Focus Area |
|-------|----------|-------------|------------|
| `metadata` | `CATEGORY_METADATA` | Package metadata validation | PEP 566, PEP 621 metadata fields |
| `wheel` | `CATEGORY_WHEEL` | Wheel-specific structure and format | PEP 427 wheel format compliance |
| `pyproject` | `CATEGORY_PYPROJECT` | pyproject.toml configuration | PEP 518/621 build system config |
| `file_structure` | `CATEGORY_FILE_STRUCTURE` | Package file organization | Directory layout, file presence |
| `files` | `CATEGORY_FILES` | Required and recommended files | README, LICENSE, CHANGELOG |
| `security` | `CATEGORY_SECURITY` | Security vulnerability checks | Known vulnerabilities, unsafe patterns |
| `quality` | `CATEGORY_QUALITY` | Code and package quality | Code style, maintainability |
| `miri_metadata` | `CATEGORY_MIRI_METADATA` | MIRI-specific metadata | SDK manifest, compliance data |
| `miri_api` | `CATEGORY_MIRI_API` | MIRI API documentation | API graphs, usage patterns |
| `miri_patterns` | `CATEGORY_MIRI_PATTERNS` | MIRI usage patterns | Example code, integration guides |
| `dependencies` | `CATEGORY_DEPENDENCIES` | Dependency specification | PEP 508, version constraints |
| `licensing` | `CATEGORY_LICENSING` | License compliance | SPDX identifiers, license files |
| `documentation` | `CATEGORY_DOCUMENTATION` | Documentation quality | Docstrings, README quality |

## Detailed Descriptions

### `metadata` - Package Metadata Validation
**Standards**: PEP 566 (Distribution Metadata), PEP 621 (pyproject.toml metadata)
**Scope**: Core package identification and description fields

Validates essential package metadata including:
- Required fields (name, version, summary)
- Optional but recommended fields (author, homepage, description)
- Metadata format and syntax compliance
- Field value validation (URLs, email addresses)

**Example Rules**:
- `PEP566-001`: Missing required metadata fields
- `PEP566-002`: Invalid email format in author field
- `PEP621-001`: Invalid pyproject.toml metadata syntax

### `wheel` - Wheel Format Compliance
**Standards**: PEP 427 (Wheel Format)
**Scope**: Wheel-specific structure, naming, and content validation

Validates wheel distribution format including:
- Filename format compliance (PEP 427)
- Internal structure (`.dist-info/` directory)
- Required metadata files (METADATA, WHEEL, RECORD)
- ZIP archive integrity

**Example Rules**:
- `PEP427-001`: Invalid wheel filename format
- `PEP427-002`: Missing .dist-info directory
- `PEP427-003`: Corrupted ZIP archive

### `pyproject` - Build Configuration
**Standards**: PEP 518 (pyproject.toml), PEP 517 (Build Interface)
**Scope**: Modern Python build system configuration

Validates pyproject.toml configuration including:
- Build system specification
- Project metadata section
- Tool-specific configuration
- Syntax and format compliance

**Example Rules**:
- `PEP518-001`: Missing build-system table
- `PEP518-002`: Invalid build backend specification
- `PEP621-001`: Invalid project metadata format

### `file_structure` - Package Organization
**Standards**: Python packaging best practices
**Scope**: Overall package directory structure and organization

Validates package structure including:
- Python package hierarchy
- Module organization
- Import structure integrity
- File naming conventions

**Example Rules**:
- `STRUCT-001`: Invalid package structure
- `STRUCT-002`: Circular import dependencies
- `STRUCT-003`: Non-standard directory layout

### `files` - Required and Recommended Files
**Standards**: Packaging best practices, community conventions
**Scope**: Presence and quality of standard package files

Validates essential package files including:
- README documentation
- LICENSE file
- CHANGELOG/HISTORY
- MANIFEST.in (for source distributions)

**Example Rules**:
- `FILE-001`: Missing README file
- `FILE-002`: Missing LICENSE file
- `FILE-003`: Missing CHANGELOG file
- `FILE-004`: Poor README quality

### `security` - Security Vulnerability Checks
**Standards**: OWASP, CVE database, security best practices
**Scope**: Known vulnerabilities and unsafe coding patterns

Validates security aspects including:
- Known vulnerable dependencies
- Hardcoded secrets or credentials
- Unsafe code patterns
- Security configuration issues

**Example Rules**:
- `SEC-001`: Known vulnerable dependency
- `SEC-002`: Hardcoded API key detected
- `SEC-003`: Unsafe use of eval()

### `quality` - Code Quality Metrics
**Standards**: PEP 8, community quality standards
**Scope**: Code maintainability, style, and quality indicators

Validates code quality including:
- Code style compliance
- Complexity metrics
- Test coverage indicators
- Documentation coverage

**Example Rules**:
- `QUAL-001`: Poor code documentation
- `QUAL-002`: High cyclomatic complexity
- `QUAL-003`: Missing type hints

### `miri_metadata` - MIRI Compliance Metadata
**Standards**: MIRI Standard specification
**Scope**: MIRI-specific metadata files and compliance data

Validates MIRI metadata including:
- SDK manifest file
- Capability declarations
- Compliance level indicators
- Agent integration metadata

**Example Rules**:
- `MIRI-001`: Missing SDK manifest
- `MIRI-002`: Invalid capability declaration
- `MIRI-003`: Incomplete compliance metadata

### `miri_api` - MIRI API Documentation
**Standards**: MIRI Standard API documentation requirements
**Scope**: API surface documentation and agent discoverability

Validates API documentation including:
- API graph completeness
- Function/method documentation
- Parameter and return type documentation
- Example usage availability

**Example Rules**:
- `API-001`: Undocumented public API
- `API-002`: Missing usage examples
- `API-003`: Incomplete API graph

### `miri_patterns` - MIRI Usage Patterns
**Standards**: MIRI Standard usage pattern requirements
**Scope**: Usage examples, integration patterns, and agent guidance

Validates usage patterns including:
- Common usage examples
- Integration patterns
- Migration guides
- Agent-specific guidance

**Example Rules**:
- `PATTERN-001`: Missing usage patterns
- `PATTERN-002`: Incomplete integration examples
- `PATTERN-003`: Missing migration guide

### `dependencies` - Dependency Specification
**Standards**: PEP 508 (Dependency Specification)
**Scope**: Package dependency declarations and version constraints

Validates dependency specifications including:
- PEP 508 format compliance
- Version constraint validity
- Dependency resolution conflicts
- Security implications

**Example Rules**:
- `DEP-001`: Invalid PEP 508 dependency format
- `DEP-002`: Overly restrictive version constraints
- `DEP-003`: Conflicting dependency requirements

### `licensing` - License Compliance
**Standards**: SPDX License List, legal compliance
**Scope**: License identification, compatibility, and compliance

Validates licensing including:
- SPDX license identifier usage
- License file presence and content
- License compatibility
- Copyright notices

**Example Rules**:
- `LIC-001`: Invalid SPDX license identifier
- `LIC-002`: Missing license file
- `LIC-003`: License compatibility conflict

### `documentation` - Documentation Quality
**Standards**: Documentation best practices, accessibility
**Scope**: Documentation presence, quality, and accessibility

Validates documentation including:
- README comprehensiveness
- API documentation completeness
- Code comment quality
- Documentation accessibility

**Example Rules**:
- `DOC-001`: Insufficient README content
- `DOC-002`: Missing API documentation
- `DOC-003`: Poor docstring quality

## Usage Examples

### Filtering by Category
```python
from miri_py.linter.rules.constants import (
    CATEGORY_METADATA,
    CATEGORY_FILES,
    CATEGORY_WHEEL
)

# Get all metadata and file validation rules
core_rules = rule_registry.filter_rules(
    categories=[CATEGORY_METADATA, CATEGORY_FILES],
    enabled_only=True
)

# Get wheel-specific rules only
wheel_rules = rule_registry.filter_rules(
    categories=[CATEGORY_WHEEL],
    enabled_only=True
)
```

### Category-Specific Validation
```python
# Validate only MIRI compliance aspects
miri_categories = [
    CATEGORY_MIRI_METADATA,
    CATEGORY_MIRI_API,
    CATEGORY_MIRI_PATTERNS
]

miri_rules = rule_registry.filter_rules(
    categories=miri_categories,
    enabled_only=True
)
```

### Progressive Validation
```python
# Start with critical categories
critical_categories = [
    CATEGORY_METADATA,
    CATEGORY_FILES,
    CATEGORY_SECURITY
]

# Add quality checks
quality_categories = critical_categories + [
    CATEGORY_QUALITY,
    CATEGORY_DOCUMENTATION
]

# Full compliance including MIRI
full_categories = quality_categories + [
    CATEGORY_MIRI_METADATA,
    CATEGORY_MIRI_API,
    CATEGORY_MIRI_PATTERNS
]
```

## Category Combinations for Validation Profiles

### Standard Package Validation
```json
{
  "name": "Standard Package Profile",
  "categories": [
    "metadata",
    "files",
    "dependencies",
    "licensing"
  ]
}
```

### Wheel Distribution Validation
```json
{
  "name": "Wheel Distribution Profile",
  "categories": [
    "wheel",
    "metadata",
    "files",
    "security"
  ]
}
```

### MIRI Compliance Validation
```json
{
  "name": "MIRI Compliance Profile",
  "categories": [
    "miri_metadata",
    "miri_api",
    "miri_patterns",
    "documentation"
  ]
}
```

## Constants Usage

Always use constants instead of string literals:

```python
from miri_py.linter.rules.constants import (
    CATEGORY_METADATA,
    CATEGORY_WHEEL,
    CATEGORY_FILES
)

# Good: Type-safe and refactoring-friendly
if rule.category == CATEGORY_METADATA:
    handle_metadata_rule(rule)

# Bad: Fragile magic strings
if rule.category == "metadata":
    handle_metadata_rule(rule)
```
