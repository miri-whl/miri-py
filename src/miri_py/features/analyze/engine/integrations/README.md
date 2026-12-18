# External Tool Integrations

This directory contains integrations with industry-standard Python packaging validation tools. Each tool serves a specific purpose in validating different aspects of Python packages and wheels.

## Overview

The MIRI linter integrates with four external validation tools to provide comprehensive package validation. Each tool has its own strengths and focuses on different aspects of package quality and compliance.

## Tool Descriptions

### 1. `twine check` - PyPI Upload Validation

**Purpose**: Validates that packages are ready for upload to PyPI
**Focus**: Metadata compliance and PyPI compatibility
**File**: `twine_check.py`

**What it validates:**
- ✅ PyPI metadata format compliance (PKG-INFO, METADATA)
- ✅ README rendering compatibility with PyPI
- ✅ Required metadata fields are present and valid
- ✅ Distribution file integrity and format
- ✅ Long description markup (reStructuredText/Markdown)

**Best for**: Ensuring packages will upload successfully to PyPI without errors

**Limitations**:
- Only checks PyPI-specific requirements
- Doesn't validate code quality or structure
- Focused on upload readiness, not comprehensive quality

---

### 2. `check-wheel-contents` - Wheel Structure Validation

**Purpose**: Validates wheel file structure and contents
**Focus**: Wheel format compliance and expected contents
**File**: `check_wheel_contents.py`

**What it validates:**
- ✅ Wheel file structure and format (ZIP-based)
- ✅ Expected files are present in wheel library
- ✅ No unexpected or suspicious files in wheel
- ✅ Proper wheel metadata (WHEEL, METADATA files)
- ✅ Library contents match expected source structure
- ✅ Top-level package detection

**Best for**: Ensuring wheels contain the right files and structure

**Limitations**:
- Only works with built wheel files (.whl)
- Doesn't check code quality or documentation
- Focused on structure, not content quality

---

### 3. `pydistcheck` - Distribution Quality Validation

**Purpose**: Validates distribution characteristics and best practices
**Focus**: Distribution size, content, and quality metrics
**File**: `pydistcheck.py`

**What it validates:**
- ✅ Distribution size limits (compressed/uncompressed)
- ✅ File count limits (prevents bloated packages)
- ✅ Suspicious files detection (`.git`, `__pycache__`, etc.)
- ✅ Path length limits (filesystem compatibility)
- ✅ Compression efficiency analysis
- ✅ Expected/unexpected directory patterns
- ✅ File extension analysis

**Best for**: Ensuring distributions are clean, efficient, and professional

**Limitations**:
- Doesn't check code functionality or documentation
- Focuses on distribution hygiene, not content quality
- May be overly strict for some legitimate use cases

---

### 4. `pyroma` - Package Metadata Quality Rating

**Purpose**: Rates package metadata quality and PyPI best practices
**Focus**: Metadata completeness and professionalism
**File**: `pyroma.py`

**What it validates:**
- ✅ Package metadata quality and completeness
- ✅ PyPI best practices compliance
- ✅ Documentation field completeness
- ✅ Classifier accuracy and appropriateness
- ✅ Overall package "professionalism" score
- ✅ Author information completeness
- ✅ License information clarity

**Best for**: Improving package metadata and PyPI presentation

**Limitations**:
- **Does not work with wheel files** (source directories only)
- Subjective scoring system
- Focused on metadata, not code quality
- May penalize packages for stylistic choices

## Integration Architecture

Each tool integration follows a consistent pattern:

```python
class ToolIntegration:
    def is_available(self) -> bool:
        """Check if tool is installed and available"""

    def validate(self, path: Path) -> Dict[str, Any]:
        """Run validation and return structured results"""
```

### Result Format

All integrations return a standardized result dictionary:

```python
{
    "passed": bool,           # True if validation passed
    "issues": List[str],      # List of issues found
    "output": str,           # Raw tool output
    "error": str,            # Error messages if any
    "returncode": int,       # Tool exit code
    "available": bool        # Whether tool was available
}
```

## Tool Compatibility Matrix

| Tool | Wheel Files | Source Dirs | Installed Packages | PyPI Packages |
|------|-------------|-------------|-------------------|---------------|
| `twine check` | ✅ | ❌ | ❌ | ❌ |
| `check-wheel-contents` | ✅ | ❌ | ❌ | ❌ |
| `pydistcheck` | ✅ | ✅ | ❌ | ❌ |
| `pyroma` | ❌ | ✅ | ❌ | ✅ |

## Usage in MIRI Linter

These tools are integrated into the **Standard WHL Compliance** validation layer:

1. **External Tools Section**: Shows results from each available tool
2. **Status Indicators**: ✅ passed, ❌ failed, ⚠️ not available, 📥 missing
3. **Issue Reporting**: Displays specific issues found by each tool
4. **Installation Guidance**: Shows `pip install` commands for missing tools

## Installation

Install all tools for complete validation coverage:

```bash
pip install twine pyroma pydistcheck check-wheel-contents
```

Or install individually as needed:

```bash
pip install twine              # PyPI upload validation
pip install check-wheel-contents  # Wheel structure validation
pip install pydistcheck        # Distribution quality validation
pip install pyroma             # Metadata quality rating
```

## What These Tools DON'T Check

**Important**: These tools focus on packaging compliance, not MIRI-specific requirements:

❌ **Not validated by external tools:**
- MIRI metadata files (`sdk-manifest.json`, `usage-patterns.json`, etc.)
- Code documentation quality
- API surface documentation
- Usage examples and tutorials
- Agent-readiness and discoverability
- MIRI Standard compliance levels

These MIRI-specific validations are handled by other layers in the MIRI linter system.

## Contributing

When adding new tool integrations:

1. Follow the existing integration pattern
2. Implement `is_available()` and `validate()` methods
3. Return standardized result format
4. Add tool description to this README
5. Update the compatibility matrix
6. Add installation instructions

## Troubleshooting

### Tool Not Available
If a tool shows as "not available":
1. Check if it's installed: `pip list | grep <tool-name>`
2. Install if missing: `pip install <tool-name>`
3. Verify it's in PATH: `which <tool-name>`

### Tool Fails to Run
If a tool fails during validation:
1. Check tool version compatibility
2. Verify input file format is supported
3. Check tool-specific configuration requirements
4. Review tool output for specific error messages

---

*This integration system ensures comprehensive validation while maintaining clear separation of concerns between different aspects of package quality.*
