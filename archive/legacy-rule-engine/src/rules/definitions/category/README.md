# Category-Based Validation Rules

This directory contains validation rules organized by functional categories that span across multiple standards and specifications. These rules address cross-cutting concerns that don't fit neatly into a single PEP or standard.

## Directory Structure

```
category/
├── README.md           # This file
├── security/          # Security vulnerability and safety rules
├── quality/           # Code quality and best practices
├── files/             # File structure and organization
└── miri/              # MIRI Standard specific rules
```

## Category Overview

### Security (`security/`)
**Purpose**: Detect security vulnerabilities, unsafe practices, and potential threats

**What It Validates**:
- Known security vulnerabilities in dependencies
- Hardcoded secrets and credentials
- Unsafe file operations and permissions
- Cryptographic weaknesses
- Input validation issues

**External Standards**:
- OWASP Top 10
- CVE Database
- GitHub Security Advisories
- PyPA Advisory Database

### Quality (`quality/`)
**Purpose**: Ensure code quality, maintainability, and Python best practices

**What It Validates**:
- PEP 8 style compliance
- Code complexity metrics
- Type annotation coverage
- Documentation quality and completeness
- Test coverage and quality
- Import organization and dependencies

**External Standards**:
- PEP 8: Style Guide for Python Code
- PEP 257: Docstring Conventions
- PEP 484: Type Hints
- PEP 526: Variable Annotations

### Files (`files/`)
**Purpose**: Validate file structure, organization, and essential project files

**What It Validates**:
- Required project files (README, LICENSE, etc.)
- Directory structure conventions
- File naming patterns
- File encoding and line endings
- Configuration file formats
- Documentation structure

**External Standards**:
- Python Packaging User Guide
- Open Source Initiative (OSI) license requirements
- GitHub/GitLab project conventions
- Sphinx documentation standards

### MIRI (`miri/`)
**Purpose**: Validate compliance with MIRI Standard requirements

**What It Validates**:
- MIRI metadata file presence and format
- API documentation coverage
- Usage pattern completeness
- Example code quality
- Cross-file consistency
- Agent-friendly structure

**External Standards**:
- MIRI Standard Specification
- JSON Schema validation
- OpenAPI/AsyncAPI compatibility

## Rule Code Format

Category-based rules use descriptive prefixes:

- **SEC-XXX**: Security rules (e.g., `SEC-001`)
- **QUAL-XXX**: Quality rules (e.g., `QUAL-001`)
- **FILE-XXX**: File structure rules (e.g., `FILE-001`)
- **MIRI-XXX**: MIRI-specific rules (e.g., `MIRI-001`)

## Cross-Category Considerations

Some validation concerns span multiple categories:

### Security + Quality
- Code review requirements
- Dependency management practices
- Error handling patterns

### Files + Quality
- Documentation organization
- Test file structure
- Configuration management

### MIRI + All Categories
- MIRI compliance often requires security, quality, and file structure adherence
- MIRI rules may reference and build upon other category rules

## Integration Patterns

### External Tool Integration
Category rules often integrate with external tools:

**Security Tools**:
- `bandit`: Python security linter
- `safety`: Dependency vulnerability scanner
- `pip-audit`: PyPA security scanner
- `semgrep`: Static analysis for security

**Quality Tools**:
- `flake8`: Style and quality checker
- `mypy`: Static type checker
- `black`: Code formatter
- `isort`: Import sorter
- `radon`: Complexity analyzer
- `vulture`: Dead code finder

**File Tools**:
- `check-manifest`: MANIFEST.in validation
- `pre-commit`: Git hook management
- `licensecheck`: License validation

### Severity Guidelines

**Critical**: Issues that prevent distribution or pose immediate security risks
- Known high-severity vulnerabilities
- Hardcoded credentials
- Missing essential files (LICENSE for public packages)

**Error**: Issues that should be fixed before release
- Code quality violations that affect functionality
- Medium-severity security issues
- Missing important documentation

**Warning**: Issues that should be addressed for best practices
- Style violations
- Low-severity security concerns
- Missing optional but recommended files

**Info**: Suggestions for improvement
- Code optimization opportunities
- Documentation enhancements
- Additional tooling recommendations

## Adding New Category Rules

### 1. Choose Appropriate Category
- **Security**: If the rule detects vulnerabilities or unsafe practices
- **Quality**: If the rule improves code maintainability or Python practices
- **Files**: If the rule validates project structure or essential files
- **MIRI**: If the rule is specific to MIRI Standard compliance

### 2. Consider Cross-Category Impact
- Does this rule relate to existing rules in other categories?
- Should it reference or build upon other validation rules?
- Are there dependencies between this rule and others?

### 3. External Tool Integration
- Can existing tools detect this issue?
- Should this rule wrap an external tool or implement custom logic?
- How does this rule complement existing tooling?

### 4. Rule Template
```json
{
  "code": "{CATEGORY}-XXX",
  "name": "Descriptive Rule Name",
  "category": "security|quality|files|miri_metadata",
  "severity": "critical|error|warning|info",
  "short_message": "Brief description of the issue",
  "long_message": "Detailed explanation with impact and context",
  "fix_message": "Specific steps to resolve the issue",
  "documentation_url": "Link to relevant documentation",
  "validator_class": "miri_py.linter.validators.{category}.{ValidatorClass}",
  "applies_to": ["wheel", "source", "installed"],
  "tags": ["category-name", "relevant", "tags"],
  "dependencies": ["external-tool-name"] // if applicable
}
```

## Maintenance Guidelines

### Regular Updates
- Monitor security databases for new vulnerabilities
- Update quality rules as Python best practices evolve
- Refresh file structure requirements based on community standards
- Evolve MIRI rules as the standard develops

### Tool Integration Updates
- Keep external tool integrations current
- Test compatibility with new tool versions
- Update rule logic when tools change behavior
- Maintain fallback validation when tools are unavailable

### Community Feedback
- Incorporate feedback from Python packaging community
- Align with PyPA recommendations
- Consider ecosystem-wide changes and trends
- Balance strictness with practical usability

This category-based organization ensures comprehensive validation coverage while maintaining clear separation of concerns and enabling focused maintenance efforts.
