# Package Types (`applies_to`) Enumeration

This document defines the package types that rules can apply to in the MIRI linter rule system.

## Overview

The `applies_to` field in rule definitions specifies which package types a rule should validate. This allows the rule engine to filter rules based on the context of validation.

## Package Type Values

| Value | Constant | Description | Examples |
|-------|----------|-------------|----------|
| `wheel` | `APPLIES_TO_WHEEL` | Wheel distribution files | `package-1.0.0-py3-none-any.whl` |
| `source` | `APPLIES_TO_SOURCE` | Source distributions and project directories | `package-1.0.0.tar.gz`, project folders |
| `installed` | `APPLIES_TO_INSTALLED` | Installed packages in site-packages | `/site-packages/package/` |
| `dist_info` | `APPLIES_TO_DIST_INFO` | Package metadata directories | `/site-packages/package-1.0.0.dist-info/` |

## Detailed Descriptions

### `wheel` - Wheel Distribution Files
**File Extension**: `.whl`
**Structure**: ZIP archive with specific layout
**Contains**: Compiled package with `.dist-info/` metadata

Wheel files are built distributions that contain:
- Package code (`.py` files, compiled extensions)
- Metadata in `.dist-info/` directory
- Installation records and checksums

**Example Rules**:
- PEP 427 filename format validation
- `.dist-info` directory structure checks
- Wheel metadata file validation
- ZIP integrity verification

### `source` - Source Distributions
**File Extensions**: `.tar.gz`, `.zip` (source distributions)
**Structure**: Project directory with build configuration
**Contains**: Source code with build instructions

Source distributions and project directories contain:
- Raw source code
- Build configuration (`pyproject.toml`, `setup.py`)
- Development files (`tests/`, `docs/`, etc.)
- Version control metadata

**Example Rules**:
- `pyproject.toml` validation (PEP 518/621)
- Build system configuration checks
- Source file structure validation
- Development file presence checks

### `installed` - Installed Packages
**Location**: `site-packages/` directory
**Structure**: Extracted package files with metadata
**Contains**: Installed package with `.dist-info/` or `.egg-info/`

Installed packages in site-packages contain:
- Package modules and subpackages
- Metadata directory (`.dist-info/` or legacy `.egg-info/`)
- Installation records
- Entry point definitions

**Example Rules**:
- Package importability validation
- Metadata consistency checks
- Agent discoverability validation
- MIRI compliance verification

### `dist_info` - Package Metadata Directories
**Location**: `.dist-info/` directory in wheels or site-packages
**Structure**: Standardized metadata files per PEP 566/427
**Contains**: Package metadata, entry points, installation records

Package metadata directories contain:
- `METADATA` file with package information (PEP 566)
- `WHEEL` file with wheel-specific metadata (PEP 427)
- `RECORD` file with installation checksums
- `entry_points.txt` with console scripts and plugins
- Optional files like `INSTALLER`, `REQUESTED`

**Example Rules**:
- METADATA file format validation (PEP 566)
- Required metadata field presence
- Entry points syntax validation
- Installation record integrity checks
- Agent discoverability metadata validation

**Key Difference**: `.dist-info` validation focuses specifically on metadata files and structure, while `installed` validation focuses on the actual package code and functionality.

## Usage in Rule Definitions

### Single Package Type
```json
{
  "code": "FILE-001",
  "name": "Missing README File",
  "applies_to": ["wheel"],
  "validator_class": "FileExistenceValidator"
}
```

### Multiple Package Types
```json
{
  "code": "PEP566-001",
  "name": "Required Metadata Fields",
  "applies_to": ["wheel", "source", "installed"],
  "validator_class": "MetadataValidator"
}
```

### Package Type Combinations

| Combination | Use Case | Example |
|-------------|----------|---------|
| `["wheel"]` | Wheel-specific validation | ZIP structure, filename format |
| `["source"]` | Build-time validation | pyproject.toml, build system |
| `["installed"]` | Runtime validation | Import checks, agent readiness |
| `["dist_info"]` | Metadata-only validation | METADATA file format, entry points |
| `["wheel", "installed"]` | Distribution validation | Metadata consistency |
| `["source", "installed"]` | Development validation | Tests, documentation |
| `["dist_info", "installed"]` | Runtime metadata validation | Agent discoverability |
| `["wheel", "dist_info"]` | Distribution metadata | Wheel and metadata validation |
| `["wheel", "source", "installed"]` | Universal validation | Required files, metadata |

## Rule Engine Filtering

The rule engine automatically filters rules based on package type:

```python
from miri_py.linter.rules.constants import APPLIES_TO_WHEEL

# Only rules with "wheel" in applies_to will be selected
wheel_rules = rule_registry.filter_rules(
    applies_to=[APPLIES_TO_WHEEL],
    enabled_only=True
)
```

## Constants Usage

Instead of using magic strings, import and use the constants:

```python
from miri_py.linter.rules.constants import (
    APPLIES_TO_WHEEL,
    APPLIES_TO_SOURCE,
    APPLIES_TO_INSTALLED
)

# Good: Using constants
if package_type == APPLIES_TO_WHEEL:
    # Handle wheel validation

# Bad: Using magic strings
if package_type == "wheel":
    # Fragile and error-prone
```

## Package Type Detection

The linter automatically detects package types based on:

| Package Type | Detection Criteria |
|--------------|-------------------|
| `wheel` | File extension `.whl` and ZIP format |
| `source` | Presence of `pyproject.toml`, `setup.py`, or directory structure |
| `installed` | Location in `site-packages/` with `.dist-info/` |
| `dist_info` | Directory ending in `.dist-info/` with `METADATA` file |

## Special Considerations

### `.dist-info` Directory
- **Wheels**: Always present in root of ZIP
- **Installed**: Present in site-packages (or `.egg-info` for legacy)
- **Source**: Not present (metadata is in build config)

### Agent Validation Context
When validating for agent readiness, the `installed` package type is most relevant because:
- Agents import from site-packages
- Runtime discoverability matters
- MIRI metadata should be accessible at runtime

### External Tool Integration
Some external tools work with specific package types:
- `twine check`: Works with wheels and source distributions
- `pyroma`: Works with source distributions only
- `pydistcheck`: Works with wheels only

## Examples

### Wheel-Only Rules
```json
{
  "code": "PEP427-001",
  "name": "Wheel Filename Format",
  "applies_to": ["wheel"],
  "description": "Validates wheel filename follows PEP 427 format"
}
```

### Universal Rules
```json
{
  "code": "FILE-001",
  "name": "Missing README",
  "applies_to": ["wheel", "source", "installed"],
  "description": "Package should contain README documentation"
}
```

### Agent-Focused Rules
```json
{
  "code": "MIRI-001",
  "name": "MIRI Metadata Presence",
  "applies_to": ["installed", "wheel"],
  "description": "Package should contain MIRI compliance metadata"
}
```

### Metadata-Specific Rules
```json
{
  "code": "PEP566-001",
  "name": "Required Metadata Fields",
  "applies_to": ["dist_info"],
  "description": "Validates METADATA file contains required fields"
}
```
