# Standards-Based Validation Rules

This directory contains validation rules based on external standards that are not Python Enhancement Proposals (PEPs). These standards come from various organizations and specifications that are relevant to Python package development and distribution.

## Directory Structure

```
standards/
├── README.md           # This file
├── rfc/               # RFC (Request for Comments) standards
├── spdx/              # SPDX License standards
└── pypi/              # PyPI-specific requirements
```

## Standards Categories

### RFC Standards (`rfc/`)
**Purpose**: Validate compliance with Internet Engineering Task Force (IETF) RFC standards

**Key RFCs for Python Packaging**:
- **RFC 5322**: Internet Message Format (email validation)
- **RFC 3986**: Uniform Resource Identifier (URI) syntax
- **RFC 6838**: Media Type Specifications (MIME types)
- **RFC 7159**: JavaScript Object Notation (JSON) format
- **RFC 3339**: Date and Time on the Internet

**What It Validates**:
- Email address format in metadata fields
- URL syntax and structure validation
- MIME type format for description content
- JSON schema compliance
- Date/time format validation

### SPDX Standards (`spdx/`)
**Purpose**: Validate license identification using Software Package Data Exchange (SPDX) standards

**SPDX Specifications**:
- **SPDX License List**: Standardized license identifiers
- **SPDX License Expressions**: License combination syntax
- **SPDX Document Format**: Software bill of materials

**What It Validates**:
- License identifier format and validity
- License expression syntax (AND, OR, WITH operators)
- License compatibility analysis
- SPDX document structure and completeness

### PyPI Standards (`pypi/`)
**Purpose**: Validate compliance with Python Package Index (PyPI) specific requirements

**PyPI Requirements**:
- **Trove Classifiers**: Official package classification system
- **Upload Requirements**: File size, format, and metadata requirements
- **Security Policies**: Package security and trust requirements
- **Naming Conventions**: Package and project naming rules

**What It Validates**:
- Classifier validity and appropriateness
- Package naming compliance
- Upload size and format limits
- Security policy adherence

## Rule Code Format

Standards-based rules use descriptive prefixes based on the standard:

- **RFC-XXX**: RFC compliance rules (e.g., `RFC-5322-001`)
- **SPDX-XXX**: SPDX license rules (e.g., `SPDX-001`)
- **PYPI-XXX**: PyPI-specific rules (e.g., `PYPI-001`)

## Detailed Standards

### RFC 5322 - Internet Message Format
**Document**: https://tools.ietf.org/html/rfc5322
**Purpose**: Email address validation in package metadata

**Validation Rules**:
- Email syntax compliance (local@domain format)
- Display name handling ("John Doe" <john@example.com>)
- Multiple email address parsing
- International domain name support

**Common Fields**:
- `Author-email`
- `Maintainer-email`
- Contact information in README files

### RFC 3986 - URI Syntax
**Document**: https://tools.ietf.org/html/rfc3986
**Purpose**: URL validation in package metadata

**Validation Rules**:
- URL scheme validation (http, https, ftp, etc.)
- Authority component validation
- Path, query, and fragment validation
- Percent-encoding compliance

**Common Fields**:
- `Home-page`
- `Download-URL`
- `Project-URL`
- Repository URLs

### SPDX License List
**Document**: https://spdx.org/licenses/
**Purpose**: Standardized license identification

**Validation Rules**:
- License identifier validity (MIT, Apache-2.0, GPL-3.0-or-later)
- License expression syntax (MIT OR Apache-2.0)
- Deprecated license handling
- Custom license documentation requirements

**License Expression Examples**:
```
# Simple licenses
MIT
Apache-2.0
GPL-3.0-or-later

# Complex expressions
MIT OR Apache-2.0
GPL-2.0-only WITH Classpath-exception-2.0
(MIT OR Apache-2.0) AND BSD-3-Clause
```

### PyPI Trove Classifiers
**Document**: https://pypi.org/classifiers/
**Purpose**: Package categorization and metadata

**Classifier Categories**:
- Development Status (Planning, Alpha, Beta, Stable, Mature, Inactive)
- Intended Audience (Developers, End Users, System Administrators)
- License (OSI Approved licenses)
- Programming Language (Python versions, other languages)
- Topic (Software categories and domains)
- Operating System (OS compatibility)
- Environment (Console, Web, GUI applications)

**Validation Rules**:
- Classifier existence in official list
- Classifier appropriateness for package type
- Consistency between classifiers
- Required classifier presence

## Common Standards Issues and Fixes

### Invalid Email Format
**Problem**: Email doesn't comply with RFC 5322
```toml
# ❌ Invalid email formats
authors = [{name = "John Doe", email = "not-an-email"}]
authors = [{name = "Jane", email = "jane@"}]
```

**Solution**: Use proper RFC 5322 format
```toml
# ✅ Valid email formats
authors = [{name = "John Doe", email = "john.doe@example.com"}]
authors = [{name = "Jane Smith", email = "jane.smith@company.org"}]
```

### Invalid URL Format
**Problem**: URLs don't comply with RFC 3986
```toml
# ❌ Invalid URL formats
homepage = "not-a-url"
repository = "github.com/user/repo"  # Missing scheme
```

**Solution**: Use proper RFC 3986 format
```toml
# ✅ Valid URL formats
homepage = "https://example.com"
repository = "https://github.com/user/repo"
```

### Invalid License Identifier
**Problem**: Non-standard license identifiers
```toml
# ❌ Invalid license identifiers
license = {text = "Custom License"}
license = {text = "MIT License"}  # Should be just "MIT"
```

**Solution**: Use SPDX license identifiers
```toml
# ✅ Valid SPDX identifiers
license = {text = "MIT"}
license = {text = "Apache-2.0"}
license = {text = "GPL-3.0-or-later"}
```

### Invalid Trove Classifiers
**Problem**: Non-existent or inappropriate classifiers
```toml
# ❌ Invalid classifiers
classifiers = [
    "Development Status :: Beta",           # Should be "4 - Beta"
    "License :: Custom",                    # Not a valid classifier
    "Programming Language :: Python :: 2", # Python 2 is deprecated
]
```

**Solution**: Use official PyPI classifiers
```toml
# ✅ Valid classifiers
classifiers = [
    "Development Status :: 4 - Beta",
    "License :: OSI Approved :: MIT License",
    "Programming Language :: Python :: 3",
    "Programming Language :: Python :: 3.8",
    "Programming Language :: Python :: 3.9",
    "Programming Language :: Python :: 3.10",
    "Programming Language :: Python :: 3.11",
]
```

## External Tool Integration

### RFC Validation Tools
- **email-validator**: RFC 5322 email validation
- **validators**: URL and format validation
- **jsonschema**: JSON format validation

### SPDX Tools
- **spdx-tools**: SPDX document processing
- **license-expression**: License expression parsing
- **licensecheck**: License detection and validation

### PyPI Tools
- **twine**: PyPI upload and metadata validation
- **pkginfo**: Package metadata extraction
- **trove-classifiers**: Official classifier list

## Adding New Standards Rules

### 1. Identify Relevant Standard
- Is there an official specification (RFC, ISO, W3C, etc.)?
- Does the standard apply to Python packaging?
- Is validation feasible and valuable?

### 2. Understand Standard Requirements
- Read the official specification
- Identify validation points and requirements
- Understand compliance levels and exceptions

### 3. Choose Validation Approach
- **External Library**: Use existing validation libraries
- **Custom Implementation**: For standards-specific logic
- **Hybrid Approach**: Combine libraries with custom validation

### 4. Rule Template
```json
{
  "code": "{STANDARD}-XXX",
  "name": "Standard Compliance Rule Name",
  "category": "metadata|files|format",
  "severity": "error|warning|info",
  "standard_reference": "RFC XXXX / SPDX / PyPI",
  "short_message": "Brief compliance issue description",
  "long_message": "Detailed explanation with standard reference",
  "fix_message": "Specific steps to achieve compliance",
  "documentation_url": "Link to official standard document",
  "validator_class": "miri_py.linter.validators.standards.{ValidatorClass}",
  "applies_to": ["wheel", "source", "installed"],
  "tags": ["standard-name", "compliance", "format"],
  "dependencies": ["validation-library"]
}
```

## Standards Maintenance

### Regular Updates
- Monitor standard updates and revisions
- Update validation rules for new standard versions
- Deprecate rules for obsolete standards
- Maintain compatibility with legacy versions

### Tool Compatibility
- Keep external validation libraries updated
- Test compatibility with new library versions
- Provide fallback validation when libraries are unavailable
- Document tool requirements and versions

### Community Alignment
- Follow Python packaging community adoption of standards
- Align with PyPA recommendations
- Consider ecosystem-wide standard adoption
- Balance strict compliance with practical usability

This standards-based organization ensures that Python packages comply with relevant external specifications while maintaining interoperability with the broader software ecosystem.
