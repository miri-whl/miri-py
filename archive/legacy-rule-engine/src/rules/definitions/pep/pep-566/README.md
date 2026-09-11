# PEP 566: Core Metadata 2.1 Validation Rules

This directory contains validation rules for **PEP 566: Metadata for Python Software Packages 2.1**.

## Overview

**PEP 566** defines version 2.1 of the core metadata specification for Python software packages. This metadata is used by installation tools, package indexes (like PyPI), and other tools in the Python packaging ecosystem.

- **Document**: https://peps.python.org/pep-0566/
- **Status**: Final (Accepted)
- **Created**: 2017-12-10
- **Supersedes**: PEP 345 (Metadata 1.2)

## What This Directory Validates

### 1. Required Fields (`required-fields.json`)
Validates the presence and format of mandatory metadata fields.

**Required Fields**:
- `Metadata-Version`: Must be "2.1" for PEP 566 compliance
- `Name`: Package name following PEP 508 naming rules
- `Version`: Package version following PEP 440 format

**Validation Checks**:
- Field presence validation
- Metadata version compatibility
- Name format compliance (alphanumeric, hyphens, underscores, periods)
- Version format compliance with PEP 440

### 2. Email Format Validation (`email-format.json`)
Validates email addresses in metadata fields according to RFC 5322.

**Email Fields**:
- `Author-email`: Author contact email
- `Maintainer-email`: Maintainer contact email

**Validation Checks**:
- RFC 5322 email format compliance
- Multiple email address handling
- Display name format (e.g., "John Doe <john@example.com>")
- Email address validation and reachability (optional)

### 3. Metadata Fields (`metadata-fields.json`)
Validates all metadata fields including optional ones for completeness and format.

**Core Fields**:
- `Summary`: One-line package description
- `Description`: Detailed package description
- `Description-Content-Type`: MIME type for description
- `Keywords`: Package keywords (comma-separated)
- `Home-page`: Package homepage URL
- `Download-URL`: Package download URL
- `Author`: Package author name
- `Maintainer`: Package maintainer name

**Classification Fields**:
- `Classifier`: Trove classifiers for package categorization
- `License`: Package license information
- `Platform`: Supported platforms

**Dependency Fields**:
- `Requires-Dist`: Runtime dependencies (PEP 508 format)
- `Provides-Extra`: Optional dependency groups
- `Requires-External`: External system dependencies

## Rule Categories

### Critical Rules (Must Fix)
- **PEP566-001**: Missing required metadata field
- **PEP566-002**: Invalid metadata version

### Error Rules (Should Fix)
- **PEP566-010**: Invalid email format
- **PEP566-003**: Invalid URL format
- **PEP566-004**: Invalid classifier
- **PEP566-005**: Invalid version format

### Warning Rules (Consider Fixing)
- **PEP566-011**: Missing author information
- **PEP566-006**: Missing description
- **PEP566-007**: Missing keywords
- **PEP566-008**: Missing homepage URL

## Common Metadata Issues and Fixes

### Missing Required Fields
**Problem**: Package missing Name, Version, or Metadata-Version
```toml
# ❌ Missing required fields
[project]
description = "My package"
```

**Solution**: Add all required fields
```toml
# ✅ Complete required fields
[project]
name = "my-package"
version = "1.0.0"
description = "My package description"
```

### Invalid Email Format
**Problem**: Malformed email addresses
```toml
# ❌ Invalid email formats
authors = [{name = "John Doe", email = "not-an-email"}]
maintainers = [{email = "missing@domain"}]
```

**Solution**: Use proper email format
```toml
# ✅ Valid email formats
authors = [{name = "John Doe", email = "john.doe@example.com"}]
maintainers = [{name = "Jane Smith", email = "jane@example.com"}]
```

### Invalid Classifiers
**Problem**: Using non-standard or deprecated classifiers
```toml
# ❌ Invalid classifiers
classifiers = [
    "Development Status :: Beta",  # Should be "4 - Beta"
    "License :: Custom License",   # Not a standard classifier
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
]
```

### Description Content Type
**Problem**: Missing or incorrect content type for descriptions
```toml
# ❌ Missing content type for Markdown
[project]
readme = "README.md"
# No content type specified
```

**Solution**: Specify correct content type
```toml
# ✅ Proper content type
[project]
readme = {file = "README.md", content-type = "text/markdown"}
```

## Metadata Sources

### pyproject.toml (PEP 621)
Modern Python packages use `pyproject.toml`:
```toml
[project]
name = "my-package"
version = "1.0.0"
description = "A sample Python package"
readme = "README.md"
authors = [{name = "John Doe", email = "john@example.com"}]
license = {text = "MIT"}
classifiers = [
    "Programming Language :: Python :: 3",
    "License :: OSI Approved :: MIT License",
]
dependencies = [
    "requests >= 2.25.0",
    "click >= 7.0",
]
```

### setup.py (Legacy)
Older packages may use `setup.py`:
```python
from setuptools import setup

setup(
    name="my-package",
    version="1.0.0",
    description="A sample Python package",
    long_description=open("README.md").read(),
    long_description_content_type="text/markdown",
    author="John Doe",
    author_email="john@example.com",
    license="MIT",
    classifiers=[
        "Programming Language :: Python :: 3",
        "License :: OSI Approved :: MIT License",
    ],
    install_requires=[
        "requests >= 2.25.0",
        "click >= 7.0",
    ],
)
```

### PKG-INFO/METADATA Files
Built distributions contain metadata in PKG-INFO or METADATA files:
```
Metadata-Version: 2.1
Name: my-package
Version: 1.0.0
Summary: A sample Python package
Author: John Doe
Author-email: john@example.com
License: MIT
Classifier: Programming Language :: Python :: 3
Classifier: License :: OSI Approved :: MIT License
```

## Validation Tools Integration

### External Tools
- **twine check**: Validates metadata for PyPI upload
- **check-manifest**: Ensures MANIFEST.in completeness
- **readme-renderer**: Validates README rendering
- **pyroma**: Rates package metadata quality

### Build Tools
- **setuptools**: Traditional build system
- **build**: Modern PEP 517/518 compliant builder
- **poetry**: Dependency management and building
- **flit**: Simple package building for pure Python

## Adding New PEP 566 Rules

When adding new metadata validation rules:

1. **Field Categories**: Group related fields (contact info, URLs, dependencies)
2. **Format Validation**: Ensure proper format for structured fields
3. **Cross-field Validation**: Check consistency between related fields
4. **Standards Compliance**: Reference relevant RFCs and PEPs

### Rule Template
```json
{
  "code": "PEP566-XXX",
  "name": "Descriptive Rule Name",
  "category": "metadata",
  "severity": "critical|error|warning",
  "pep_reference": "PEP 566",
  "pep_section": "Specific Field Name",
  "pep_url": "https://peps.python.org/pep-0566/#field-name",
  "standard_reference": "RFC XXXX (if applicable)",
  "short_message": "Brief description",
  "long_message": "Detailed explanation with impact",
  "fix_message": "Specific steps to resolve",
  "applies_to": ["wheel", "source", "installed"],
  "tags": ["pep566", "metadata", "field-category"]
}
```

## Related Standards

- **PEP 440**: Version Identification and Dependency Specification
- **PEP 508**: Dependency Specification for Python Software Packages
- **PEP 621**: Storing project metadata in pyproject.toml
- **PEP 643**: Metadata for Python Software Packages 2.2 (successor)
- **RFC 5322**: Internet Message Format (for email validation)

This ensures that package metadata is complete, accurate, and compatible with the Python packaging ecosystem.
