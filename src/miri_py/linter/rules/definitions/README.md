# Rule Definitions Directory Structure

This directory contains all validation rule definitions organized by PEP and category for better maintainability and discoverability.

## Directory Structure

```
definitions/
├── README.md                    # This file
├── pep/                        # Rules organized by PEP
│   ├── pep-427/               # PEP 427: Wheel Format
│   │   ├── filename.json      # Wheel filename validation
│   │   ├── structure.json     # Wheel internal structure
│   │   └── metadata.json      # Wheel metadata files
│   ├── pep-440/               # PEP 440: Version Identification
│   │   └── version.json       # Version format validation
│   ├── pep-508/               # PEP 508: Dependency Specification
│   │   ├── dependencies.json  # Dependency format validation
│   │   └── markers.json       # Environment markers
│   ├── pep-517/               # PEP 517: Build System Interface
│   │   └── build-system.json  # Build system validation
│   ├── pep-518/               # PEP 518: Build System Requirements
│   │   └── build-requirements.json
│   ├── pep-566/               # PEP 566: Core Metadata 2.1
│   │   ├── required-fields.json
│   │   ├── optional-fields.json
│   │   ├── email-format.json
│   │   ├── classifiers.json
│   │   └── urls.json
│   ├── pep-621/               # PEP 621: pyproject.toml metadata
│   │   ├── project-table.json
│   │   ├── dynamic-fields.json
│   │   └── entry-points.json
│   └── pep-643/               # PEP 643: Source Distribution Metadata
│       └── source-metadata.json
├── category/                   # Rules organized by category
│   ├── security/              # Security-related rules
│   │   ├── vulnerabilities.json
│   │   ├── secrets.json
│   │   ├── file-operations.json
│   │   └── cryptography.json
│   ├── quality/               # Code quality rules
│   │   ├── style.json         # PEP 8 style rules
│   │   ├── typing.json        # Type annotation rules
│   │   ├── complexity.json    # Code complexity rules
│   │   └── documentation.json # Documentation quality
│   ├── files/                 # File structure rules
│   │   ├── essential-files.json  # README, LICENSE, etc.
│   │   ├── structure.json     # Package layout
│   │   └── encoding.json      # File encoding rules
│   └── miri/                  # MIRI-specific rules
│       ├── metadata.json      # MIRI metadata files
│       ├── api-coverage.json  # API documentation
│       └── patterns.json      # Usage patterns
└── standards/                  # Non-PEP standards
    ├── rfc/                   # RFC standards
    │   ├── rfc-5322.json      # Email format (RFC 5322)
    │   └── rfc-3986.json      # URI format (RFC 3986)
    ├── spdx/                  # SPDX License standards
    │   └── license-ids.json
    └── pypi/                  # PyPI-specific rules
        └── classifiers.json
```

## Organization Principles

### By PEP (Primary Organization)
- Each PEP gets its own directory under `pep/`
- Rules are grouped by logical sections within each PEP
- Makes it easy to find all rules related to a specific standard

### By Category (Cross-cutting Concerns)
- Security, quality, and other cross-cutting rules
- Rules that don't map to a specific PEP
- Organizational rules (file structure, etc.)

### By Standards (External Standards)
- RFC, SPDX, and other non-PEP standards
- PyPI-specific requirements

## File Naming Convention

- Use kebab-case for file names: `required-fields.json`
- Group related rules in the same file when logical
- Split into separate files when a category becomes large (>10 rules)
- Use descriptive names that indicate the rule focus

## Rule Code Prefixes

| Prefix | Category | Example |
|--------|----------|---------|
| `PEP427-` | PEP 427 rules | `PEP427-001` |
| `PEP566-` | PEP 566 rules | `PEP566-001` |
| `SEC-` | Security rules | `SEC-001` |
| `QUAL-` | Quality rules | `QUAL-001` |
| `FILE-` | File structure | `FILE-001` |
| `MIRI-` | MIRI-specific | `MIRI-001` |

## Loading Order

Rules are loaded in the following order:
1. PEP rules (by PEP number)
2. Category rules (alphabetically)
3. Standards rules (alphabetically)
4. Custom rules (if any)

Later rules can override earlier rules with the same code.
