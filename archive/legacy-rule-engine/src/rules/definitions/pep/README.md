# PEP-Based Validation Rules

This directory contains validation rules organized by Python Enhancement Proposal (PEP) numbers. Each subdirectory focuses on rules that validate compliance with a specific PEP.

## Directory Structure

```
pep/
├── README.md           # This file
├── pep-427/           # PEP 427: Wheel Format
├── pep-440/           # PEP 440: Version Identification and Dependency Specification
├── pep-508/           # PEP 508: Dependency Specification for Python Software Packages
├── pep-517/           # PEP 517: A build-system independent format for source trees
├── pep-518/           # PEP 518: Specifying Minimum Build System Requirements
├── pep-566/           # PEP 566: Metadata for Python Software Packages 2.1
├── pep-621/           # PEP 621: Storing project metadata in pyproject.toml
└── pep-643/           # PEP 643: Metadata for Python Software Packages 2.2
```

## PEP Categories

### Core Packaging Standards

#### PEP 427 - Wheel Format
**Purpose**: Validates wheel file structure and naming conventions
**Document**: https://peps.python.org/pep-0427/
**Checks**:
- Wheel filename format compliance
- Internal directory structure (.dist-info, WHEEL, METADATA files)
- File permissions and compression
- Platform and ABI tag validity

#### PEP 566 - Core Metadata 2.1
**Purpose**: Validates package metadata fields and formats
**Document**: https://peps.python.org/pep-0566/
**Checks**:
- Required metadata fields (Name, Version, Metadata-Version)
- Email format validation (Author-email, Maintainer-email)
- URL format validation (Home-page, Download-URL)
- Classifier validity and appropriateness
- Description format and rendering

#### PEP 621 - pyproject.toml Metadata
**Purpose**: Validates project metadata in pyproject.toml files
**Document**: https://peps.python.org/pep-0621/
**Checks**:
- Project table structure and required fields
- Dynamic field declarations
- Entry points format and validity
- Dependency specifications
- Optional dependencies (extras)

### Version and Dependency Management

#### PEP 440 - Version Identification
**Purpose**: Validates version number formats and schemes
**Document**: https://peps.python.org/pep-0440/
**Checks**:
- Version number format compliance
- Pre-release and post-release version handling
- Development release formats
- Version comparison and ordering

#### PEP 508 - Dependency Specification
**Purpose**: Validates dependency requirement strings
**Document**: https://peps.python.org/pep-0508/
**Checks**:
- Dependency name format
- Version specifier syntax
- Environment markers
- URL-based dependencies

### Build System Standards

#### PEP 517 - Build System Interface
**Purpose**: Validates build system configuration
**Document**: https://peps.python.org/pep-0517/
**Checks**:
- Build backend specification
- Build system hooks availability
- Source tree structure requirements

#### PEP 518 - Build System Requirements
**Purpose**: Validates build system requirement declarations
**Document**: https://peps.python.org/pep-0518/
**Checks**:
- build-system table presence and format
- requires field validation
- build-backend specification

### Future Standards

#### PEP 643 - Metadata 2.2
**Purpose**: Validates next-generation metadata features
**Document**: https://peps.python.org/pep-0643/
**Checks**:
- Enhanced metadata fields
- Improved dependency specifications
- Extended classifier support

## Rule Code Format

PEP-based rules use the format: `PEP{number}-{sequence}`

Examples:
- `PEP427-001`: First PEP 427 rule (wheel filename format)
- `PEP566-010`: Tenth PEP 566 rule (email format validation)
- `PEP621-005`: Fifth PEP 621 rule (pyproject.toml structure)

## Adding New PEP Rules

### 1. Create PEP Directory
```bash
mkdir -p src/miri_py/linter/rules/definitions/pep/pep-{number}
```

### 2. Create Rule Files
Organize rules by logical sections within the PEP:
- `required-fields.json` - Required field validation
- `format-validation.json` - Format and syntax validation
- `compatibility.json` - Backward compatibility rules

### 3. Rule Definition Template
```json
{
  "name": "PEP {number} {Section} Rules",
  "description": "Validation rules for PEP {number} {section} compliance",
  "version": "1.0.0",
  "author": "MIRI Linter Team",
  "license": "MIT",
  "pep_reference": "PEP {number}",
  "pep_url": "https://peps.python.org/pep-{number}/",
  "rules": [
    {
      "code": "PEP{number}-001",
      "name": "Rule Name",
      "category": "metadata|wheel|pyproject",
      "severity": "critical|error|warning|info",
      "pep_reference": "PEP {number}",
      "pep_section": "Specific Section Name",
      "pep_url": "https://peps.python.org/pep-{number}/#section-anchor",
      "short_message": "Brief description of the issue",
      "long_message": "Detailed explanation of the problem and impact",
      "fix_message": "How to resolve this issue",
      "validator_class": "miri_py.linter.validators.{category}.{ValidatorClass}",
      "applies_to": ["wheel", "source", "installed"],
      "tags": ["pep{number}", "relevant", "tags"]
    }
  ]
}
```

### 4. Validation
Always validate new rules against the schema:
```bash
poetry run miri validate-rules src/miri_py/linter/rules/definitions/pep/pep-{number}/
```

## Cross-PEP Considerations

Some validation rules may span multiple PEPs. In such cases:

1. **Primary PEP**: Place the rule in the directory of the primary PEP
2. **Documentation**: Reference all relevant PEPs in the rule definition
3. **Tags**: Include tags for all relevant PEPs (e.g., `["pep566", "pep621"]`)

## Maintenance Guidelines

### Regular Updates
- Monitor PEP status changes (Draft → Accepted → Final)
- Update rules when PEPs are revised or superseded
- Add new rules for newly accepted PEPs

### Deprecation Process
When PEPs are superseded:
1. Mark old rules as deprecated in rule definitions
2. Add migration guidance in fix_message
3. Implement new PEP rules alongside old ones
4. Provide transition period before removing old rules

### Documentation Links
- Always link to the official PEP document
- Use section-specific anchors when possible
- Include rationale for each rule's necessity
- Provide examples of both valid and invalid cases

This organization ensures that validation rules stay current with Python packaging standards and provides clear guidance for package developers on compliance requirements.
