# PEP 427: Wheel Format Validation Rules

This directory contains validation rules for **PEP 427: A Standard for Built Distributions**.

## Overview

**PEP 427** defines the wheel format, a built distribution format for Python packages that is intended to replace the older egg format. Wheels are ZIP files with a specific structure and naming convention.

- **Document**: https://peps.python.org/pep-0427/
- **Status**: Final (Accepted)
- **Created**: 2012-10-26
- **Python Version**: All versions

## What This Directory Validates

### 1. Wheel Filename Format (`filename.json`)
Validates that wheel filenames follow the PEP 427 naming convention:
```
{name}-{version}(-{build tag})?-{python tag}-{abi tag}-{platform tag}.whl
```

**Checks Include**:
- Correct filename structure and components
- Valid Python version tags (py2, py3, cp38, etc.)
- Valid ABI tags (none, abi3, cp38m, etc.)
- Valid platform tags (any, linux_x86_64, win32, etc.)
- Proper handling of build tags (optional)

**Example Valid Filenames**:
- `package-1.0.0-py3-none-any.whl`
- `numpy-1.21.0-cp39-cp39-linux_x86_64.whl`
- `mypackage-2.0.0-1-py2.py3-none-any.whl` (with build tag)

### 2. Wheel Internal Structure (`structure.json`)
Validates the internal directory structure and required files within wheel archives.

**Required Components**:
- `.dist-info/` directory with proper naming
- `METADATA` file (package metadata)
- `WHEEL` file (wheel-specific metadata)
- `RECORD` file (file manifest with checksums)

**Optional Components**:
- `top_level.txt` (top-level package names)
- `INSTALLER` (tool that installed the wheel)
- `entry_points.txt` (console scripts and entry points)

**Validation Checks**:
- Presence of required files
- Correct `.dist-info` directory naming
- Valid ZIP archive structure
- File integrity and checksums

### 3. Wheel Metadata (`wheel-metadata.json`)
Validates wheel-specific metadata files and their contents.

**WHEEL File Validation**:
- Required fields: `Wheel-Version`, `Generator`, `Root-Is-Purelib`, `Tag`
- Version compatibility
- Generator tool information
- Purelib vs. platlib classification

**METADATA File Validation**:
- Compliance with PEP 566 (Core Metadata 2.1)
- Required metadata fields
- Format validation

**RECORD File Validation**:
- CSV format compliance
- File path accuracy
- Checksum verification (when possible)
- Completeness of file listing

## Rule Categories

### Critical Rules (Must Fix)
- **PEP427-001**: Invalid wheel filename format
- **PEP427-010**: Missing .dist-info directory
- **PEP427-011**: Missing METADATA file
- **PEP427-012**: Missing WHEEL file
- **PEP427-014**: Corrupted ZIP archive

### Error Rules (Should Fix)
- **PEP427-002**: Invalid Python tag
- **PEP427-003**: Invalid ABI tag
- **PEP427-013**: Invalid RECORD file

### Warning Rules (Consider Fixing)
- Missing optional files (top_level.txt)
- Unusual but valid tag combinations
- Deprecated generator tools

## Common Issues and Fixes

### Invalid Filename Format
**Problem**: Wheel filename doesn't follow PEP 427 convention
```
# ❌ Invalid
mypackage.whl
mypackage-1.0.whl
mypackage-1.0-py3.whl
```

**Solution**: Use proper build tools
```bash
# ✅ Correct approach
python -m build --wheel
# or
pip wheel .
```

### Missing Required Files
**Problem**: Wheel missing .dist-info directory or required files

**Solution**: Use standard build tools that generate proper wheel structure:
- `build` (recommended): `python -m build`
- `setuptools`: `python setup.py bdist_wheel`
- `poetry`: `poetry build`

### Corrupted Archive
**Problem**: Wheel file is not a valid ZIP archive

**Solution**: Regenerate the wheel using proper build tools, check for:
- Disk space during build
- File system permissions
- Build tool compatibility

## Integration with Build Tools

### Recommended Build Tools
1. **build** (PEP 517/518 compliant)
   ```bash
   pip install build
   python -m build --wheel
   ```

2. **setuptools** (traditional)
   ```bash
   python setup.py bdist_wheel
   ```

3. **poetry** (modern dependency management)
   ```bash
   poetry build
   ```

### CI/CD Integration
Add wheel validation to your CI pipeline:
```yaml
- name: Validate wheel format
  run: |
    python -m build --wheel
    miri lint dist/*.whl
```

## External Tool Integration

This directory's rules complement external tools:
- **check-wheel-contents**: Validates wheel contents and structure
- **twine check**: Validates metadata for PyPI upload
- **auditwheel** (Linux): Repairs and validates Linux wheels
- **delocate** (macOS): Repairs and validates macOS wheels

## Adding New PEP 427 Rules

When adding new rules to this directory:

1. **Reference the PEP**: Always include `pep_reference: "PEP 427"`
2. **Use Specific Sections**: Link to specific PEP 427 sections
3. **Provide Examples**: Include both valid and invalid examples
4. **Consider Compatibility**: Account for different Python versions and platforms

### Rule Template
```json
{
  "code": "PEP427-XXX",
  "name": "Descriptive Rule Name",
  "category": "wheel",
  "severity": "critical|error|warning",
  "pep_reference": "PEP 427",
  "pep_section": "Specific Section Name",
  "pep_url": "https://peps.python.org/pep-0427/#section-anchor",
  "short_message": "Brief description",
  "long_message": "Detailed explanation with impact",
  "fix_message": "Specific steps to resolve",
  "applies_to": ["wheel"],
  "tags": ["pep427", "wheel", "format"]
}
```

## Related Standards

- **PEP 566**: Core Metadata 2.1 (for METADATA file content)
- **PEP 440**: Version Identification (for version tags)
- **PEP 425**: Compatibility Tags (for platform/ABI tags)
- **PEP 517/518**: Build system interface (for wheel generation)

This ensures that wheels are properly formatted, installable, and compatible with the Python packaging ecosystem.
