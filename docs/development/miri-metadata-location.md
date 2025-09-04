# MIRI Metadata Location Strategy

This document describes how MIRI metadata files are located and stored in different deployment contexts.

## Overview

MIRI metadata files (`sdk-manifest.json`, `usage-patterns.json`, etc.) need to be accessible both during development and after package installation. The location strategy automatically adapts based on the deployment context.

## Location Strategy

### 1. Source Development (`package/miri-metadata/`)

**When**: Working with source code during development
**Location**: `src/package_name/miri-metadata/`

```
my-project/
├── src/
│   └── mypackage/
│       ├── __init__.py
│       ├── core/
│       └── miri-metadata/          ← Development location
│           ├── sdk-manifest.json
│           ├── usage-patterns.json
│           └── examples-index.json
└── pyproject.toml
```

**Advantages**:
- Easy to find during development
- Version controlled with source code
- Accessible for editing and testing

### 2. Installed Packages (`.dist-info/`)

**When**: Package is installed via pip
**Location**: `site-packages/package_name-version.dist-info/`

```
site-packages/
├── mypackage/
│   ├── __init__.py
│   └── core/
└── mypackage-1.0.0.dist-info/
    ├── METADATA
    ├── WHEEL
    ├── RECORD
    ├── sdk-manifest.json      ← Production location
    ├── usage-patterns.json
    └── examples-index.json
```

**Advantages**:
- Standard wheel metadata location
- Follows Python packaging conventions
- Automatically included in wheel distributions
- Accessible via standard package discovery

## Implementation

### Automatic Detection

The system automatically detects the appropriate location:

```python
def _find_metadata_directory(package_dir: Path) -> Path:
    """Find the appropriate MIRI metadata directory."""
    
    # Check if this is an installed package
    if package_dir.parent.name == "site-packages":
        # Look for corresponding .dist-info directory
        site_packages = package_dir.parent
        package_name = package_dir.name
        
        dist_info_dirs = list(site_packages.glob(f"{package_name}-*.dist-info"))
        if not dist_info_dirs:
            # Try with underscores replaced with hyphens
            alt_name = package_name.replace("_", "-")
            dist_info_dirs = list(site_packages.glob(f"{alt_name}-*.dist-info"))
            
        if dist_info_dirs:
            return dist_info_dirs[0]
    
    # Default: source development location
    return package_dir / "miri-metadata"
```

### Components Updated

1. **MetadataGenerator** (`src/miri_py/core/generator.py`)
   - Uses `_determine_metadata_directory()` instead of hardcoded path
   - Supports both development and installation contexts

2. **MiriValidator** (`src/miri_py/core/validator.py`) 
   - Uses `_find_metadata_directory()` for validation
   - Looks in correct location based on context

3. **Runtime Discovery** (`src/miri_py/core/templates.py`)
   - Template includes helper function for runtime discovery
   - Enables installed packages to find their metadata

## Usage Examples

### Development Workflow

```python
from miri_py.core.generator import MetadataGenerator

# Generate metadata during development
generator = MetadataGenerator(Path("./my-project"))
generator.generate_all_metadata()
# → Writes to src/mypackage/miri-metadata/
```

### Runtime Discovery

```python
from mypackage import get_agent_metadata

# Works whether package is installed or in development
metadata = get_agent_metadata()
print(metadata["examples"])  # Access usage patterns
```

### Validation

```python
from miri_py.core.validator import MiriValidator

validator = MiriValidator()
result = validator.validate_project(Path("."))
# → Looks in appropriate metadata directory
```

## Wheel Building Integration

### Current Status

Currently maintains backward compatibility with `package/miri-metadata/` for source development. 

### Future Enhancement

When wheel building integration is added, metadata will be:

1. **Generated** in source: `src/package/miri-metadata/`
2. **Copied** during build: → `build/lib/package/miri-metadata/`
3. **Relocated** in wheel: → `.dist-info/` directory
4. **Accessible** after install: via `.dist-info/` discovery

### Build Tool Integration

```toml
# pyproject.toml
[tool.miri]
metadata_in_wheel = true  # Copy to .dist-info during build

[build-system]
requires = ["setuptools", "miri-py"]
build-backend = "setuptools.build_meta"
```

## Migration Guide

### Existing Projects

Existing projects with `miri-metadata/` directories continue to work unchanged. No migration required.

### New Projects

New projects automatically use the enhanced location strategy:

1. **Development**: Metadata in `src/package/miri-metadata/`
2. **Distribution**: Metadata copied to `.dist-info/` during wheel build
3. **Installation**: Runtime discovery finds metadata in `.dist-info/`

## Benefits

1. **Standards Compliance**: Follows Python packaging conventions
2. **Universal Access**: Works in development and production
3. **Automatic Discovery**: No manual configuration required
4. **Backward Compatible**: Existing workflows continue working
5. **Future Ready**: Foundation for wheel building integration

## Testing

Comprehensive test suite covers:

- Source project detection
- Installed package detection  
- Underscore/hyphen name conversion
- Fallback behavior
- Custom output directory override
- Edge cases and malformed structures

Run tests:
```bash
poetry run pytest tests/unit/core/test_metadata_directory_detection.py -v
```

## See Also

- [PEP 427 - The Wheel Binary Package Format](https://peps.python.org/pep-0427/)
- [Python Packaging User Guide](https://packaging.python.org/)
- [MIRI Standard Specification](../index.md)
