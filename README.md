# miri-py

<div align="center">
  <img src="assets/img/miri-green.png" alt="MIRI Standard" width="200"/>
</div>

Python implementation tools for the [MIRI Standard](https://github.com/miri-whl/miri-standard) - CLI tools and libraries for creating agent-friendly packages.

## Overview

The MIRI Standard addresses a fundamental gap in how software packages communicate with autonomous agents. `miri-py` provides the essential tooling ecosystem to help Python developers create, validate, and maintain MIRI-compliant packages.

## Features

### 🤖 **MIRI Enhanced Packaging** (New!)
- **MIRI-Enhanced Wheels**: Create distinctively marked packages with embedded agent metadata
- **Automated Metadata Generation**: Extract API documentation, usage patterns, and examples from source code
- **Multi-Tier Validation**: 6-layer validation covering Standard WHL, External Tools, MIRI Compliance, Quality Assessment, Best Practices, and Changelog & Documentation
- **Wheel Discovery**: Intelligent detection and analysis of packages from multiple sources

### 🛠️ **Core Tooling**
- **CLI Tools**: Complete command-line interface for MIRI operations
- **Project Initialization**: Bootstrap new or existing projects with MIRI compliance
- **Validation Engine**: Comprehensive compliance checking with 50+ validation rules
- **Schema Validation**: JSON schema validation for all MIRI metadata files
- **Build Integration**: Seamless integration with setuptools, Poetry, and other build tools

### 📊 **Quality Assurance & Reporting**
- **6-Layer Validation System**: Standard WHL, External Tools, MIRI Compliance, Quality Assessment, Best Practices, Changelog & Documentation
- **Tool-Specific Attribution**: Precise identification of issues by specific tools (pylint, twine, pyroma, etc.)
- **Reference URLs**: Direct links to standards documentation (PEP 427, Keep a Changelog, etc.)
- **Rich Table Output**: Professional formatting with text wrapping and detailed breakdown
- **CSV Export**: Export detailed analysis results for data analysis and integration
- **PEP Standards Compliance**: Automated checking for PEP 427, 639, 621, 517/518, 440
- **External Tools Integration**: `twine`, `pyroma`, `pydistcheck`, `check-wheel-contents`
- **Rule-Based Validation**: Configurable validation profiles and rule filtering

## 🚀 Quick Start

**New to MIRI-py? Get started in 30 seconds!**

```bash
git clone https://github.com/miri-whl/miri-py.git
cd miri-py
make setup
make qa-dashboard
```

👉 **[Complete Quick Start Guide →](QUICKSTART.md)**

## 📋 **MIRI Enhanced Packaging Workflow**

### 🏗️ **Creating MIRI-Enhanced Packages**

```bash
# 1. Initialize MIRI in your project
miri init --template=advanced

# 2. Generate agent metadata from source code
miri generate --force

# 3. Build MIRI-enhanced wheel with distinctive naming
miri build --miri-suffix --validate-first

# 4. Validate the enhanced package
miri lint dist/*-miri-*.whl --enhanced
```

### 🔍 **Package Analysis & Validation**

```bash
# Rich table validation with detailed breakdown
miri lint package.whl --detailed

# Export results to CSV for data analysis
miri lint package.whl --export-csv ./analysis-results

# Focus on specific validation layers
miri lint package.whl --detailed --focus=miri --focus=changelog

# Comprehensive enhanced validation
miri lint package.whl --enhanced --no-external-tools

# Validate installed packages with wheel discovery
miri lint package_name --wheel-mode=auto

# Filter by specific categories or rules
miri lint package.whl --categories=miri-metadata,wheel --severity=error
miri lint package.whl --profile=agent-readiness --rules=MIRI-001,MIRI-002

# Download wheels for analysis if missing
miri lint installed_package --download-wheel --wheel-cache-dir=.cache
```

### 📊 **Enhanced Reporting Features**

**Rich Table Output with Tool Attribution:**
- **Specific Tool Names**: Each error/warning shows exactly which tool found it (twine, pyroma, check-wheel-contents, etc.)
- **Reference URLs**: Direct links to documentation for each rule and standard
- **Text Wrapping**: Long descriptions wrap properly up to 3 lines for better readability
- **Professional Layout**: Source → Reference → Description column order for optimal information flow

**CSV Data Export:**
```bash
# Export comprehensive analysis to timestamped CSV files
miri lint package.whl --export-csv ./analysis
# Creates: summary-YYYYMMDD-HHMMSS.csv, layer-scores-*.csv, errors-*.csv, warnings-*.csv, suggestions-*.csv
```

**6-Layer Validation System:**
1. **Standard WHL** - PEP 427 compliance and wheel structure
2. **External Tools** - Integration with twine, pyroma, check-wheel-contents  
3. **MIRI Compliance** - MIRI Standard validation rules
4. **Quality Assessment** - Code quality metrics and best practices
5. **Best Practices** - Industry standard Python packaging practices
6. **Changelog & Documentation** - Version history and documentation standards

### 📦 **MIRI Metadata Structure**

```
your_package/
├── src/
│   └── package_name/
│       ├── __init__.py
│       ├── miri-metadata/              # ← Agent-readable metadata
│       │   ├── sdk-manifest.json       # API documentation
│       │   ├── usage-patterns.json     # Code examples
│       │   ├── examples-index.json     # Examples catalog
│       │   └── migration-guide.json    # Version migration (optional)
│       └── ... (your source code)
└── dist/
    ├── package-1.0.0-py3-none-any.whl        # Standard wheel
    └── package-1.0.0-miri-py3-none-any.whl   # MIRI-enhanced wheel
```

### ⚡ **Generated Metadata Files**

| File | Purpose | Generated From |
|------|---------|----------------|
| `sdk-manifest.json` | Complete API surface documentation | AST analysis, type annotations, docstrings |
| `usage-patterns.json` | Executable code examples and patterns | Example extraction, test analysis |
| `examples-index.json` | Catalog of available tutorials | Examples directory scanning |
| `migration-guide.json` | Version migration information | Version comparison, breaking changes |

## 🎯 **Multi-Tier Validation Framework**

### 🏆 **Four-Layer Quality Assessment**

| Layer | Focus | Score Weight | Validation Tools |
|-------|-------|--------------|------------------|
| **Standard WHL Compliance** | PEP standards, packaging quality | 25% | `twine`, `pyroma`, `pydistcheck`, `check-wheel-contents` |
| **MIRI Standard Compliance** | Agent metadata, discoverability | 35% | MIRI rule engine, schema validation |
| **SDK Quality Assessment** | API design, documentation | 25% | AST analysis, docstring coverage |
| **Best Practices** | Security, performance, maintainability | 15% | Code complexity, dependency analysis |

### 📊 **Compliance Levels**

- **🔴 NONE** (0-25): Basic package, no MIRI compliance
- **🟡 PARTIAL** (26-60): Some MIRI features, needs improvement
- **🟢 FULL** (61-85): Good MIRI compliance, agent-usable
- **⭐ ENHANCED** (86-100): Excellent MIRI compliance, exemplary

### 🔧 **PEP Standards Validated**

| PEP | Standard | Validation Focus | Why Important |
|-----|----------|------------------|---------------|
| **PEP 427** | Wheel Binary Package Format | Wheel structure, metadata | Reliable cross-platform installation |
| **PEP 639** | Improving License Clarity | License files, SPDX identifiers | Automated license compliance |
| **PEP 621** | Storing Project Metadata | pyproject.toml completeness | Standardized metadata access |
| **PEP 517/518** | Build System Specification | Build configuration | Reproducible builds |

### 🎛️ **Rule-Based Validation Engine**

```bash
# 50+ validation rules organized by category
miri lint --categories=files,wheel,metadata,miri-metadata,miri-api,miri-patterns

# Configurable validation profiles
miri lint --profile=agent-readiness    # AI agent compatibility
miri lint --profile=basic-compliance   # Essential requirements only
miri lint --profile=miri-full-compliance  # Complete MIRI validation

# Fine-grained rule control
miri lint --rules=MIRI-001,MIRI-002,FILE-001 --severity=error,warning
```

## Installation

### For Users
```bash
pip install miri-py
```

### For Development
```bash
git clone https://github.com/miri-whl/miri-py.git
cd miri-py
make setup  # One command setup with Poetry, dependencies, and git hooks
```

## Development Workflow

### Initialize MIRI in an Existing Project

```bash
cd your-python-project
miri init
```

This will:
- Add MIRI configuration to `pyproject.toml`
- Create the required directory structure
- Generate initial example files
- Set up discovery APIs in your package

### Validate MIRI Compliance

```bash
miri validate
```

### Generate Agent Metadata

```bash
miri generate
```

### Quick Compliance Check

```bash
miri check
```

## CLI Commands

### `miri init`

Initialize MIRI Standard in existing project.

```bash
miri init                    # Basic initialization
miri init --template=advanced --force  # Advanced template, overwrite existing
miri init --package-name=my_pkg        # Specify package name
```

### `miri validate`

Validate MIRI compliance with detailed reporting.

```bash
miri validate                # Full validation
miri validate --strict       # Strict validation rules
miri validate --fix-auto     # Apply automatic fixes
miri validate --output=json  # JSON output format
```

### `miri generate`

Generate agent metadata from source code.

```bash
miri generate                      # Generate all metadata
miri generate --manifest-only      # SDK manifest only
miri generate --patterns-only      # Usage patterns only
miri generate --from-tests         # Include test patterns
miri generate --include-api-graph  # Generate API relationship graph
```

### `miri check`

Quick compliance check for CI/CD.

```bash
miri check           # Basic check
miri check --ci      # CI-friendly output
miri check --summary # Summary only
```

### `miri build`

Build package with MIRI metadata.

```bash
miri build                 # Build with metadata generation
miri build --validate-first # Validate before building
miri build --wheel-only    # Build wheel only
```

## Library Usage

```python
from miri_py import MiriValidator, MetadataGenerator

# Validate project compliance
validator = MiriValidator()
result = validator.validate_project("path/to/project")

if result.is_compliant:
    print(f"✓ Project is MIRI compliant ({result.compliance_level})")
else:
    print("✗ Compliance issues found:")
    for error in result.errors:
        print(f"  - {error}")

# Generate metadata
generator = MetadataGenerator("path/to/project")
generator.generate_all_metadata()
```

## Project Structure

A MIRI-compliant project includes:

```
your_package/
├── __init__.py              # Enhanced with discovery APIs
├── core.py                  # Your main code
├── examples/                # Required: Example code
│   ├── __init__.py         # Example discovery
│   ├── quickstart.py       # Required: Basic usage
│   ├── authentication.py   # Auth patterns
│   └── use_cases/          # Real-world scenarios
├── docs/                   # Optional: Embedded docs
│   ├── __init__.py
│   └── api_reference.md
├── templates/              # Optional: Code templates
│   └── __init__.py
└── agent-metadata/         # Auto-generated
    ├── sdk-manifest.json   # API index
    ├── usage-patterns.json # Code patterns
    └── migration-guide.json # Version changes
```

## Configuration

Add to your `pyproject.toml`:

```toml
[tool.miri]
enabled = true
version = "1.0"
compliance = "full"

[tool.miri.agent-metadata]
generate = true
validate-schemas = true
include-api-graph = true

[tool.miri.examples]
directory = "examples"
auto-generate-index = true
complexity-levels = ["beginner", "intermediate", "advanced"]

[tool.setuptools.package-data]
your_package = [
    "examples/*.py",
    "examples/**/*.py",
    "docs/*.md",
    "templates/*.py",
    "agent-metadata/*.json"
]
```

## What Makes a Package MIRI-Compliant?

### Minimal Compliance
- ✅ Examples directory with `quickstart.py`
- ✅ Discovery APIs in main `__init__.py`
- ✅ MIRI configuration in `pyproject.toml`

### Partial Compliance
- ✅ All minimal requirements
- ✅ Additional example files
- ✅ Documentation directory OR agent metadata

### Full Compliance
- ✅ All partial requirements
- ✅ Complete agent metadata (auto-generated)
- ✅ Documentation directory
- ✅ Templates directory
- ✅ Schema validation passing

## Integration with Build Tools

### setuptools

```python
# setup.py or pyproject.toml
from miri_py.build import MiriBuildHook

# Automatic metadata generation during build
```

### Poetry

```bash
poetry add miri-py
poetry run miri init
```

### Pre-commit

```yaml
# .pre-commit-config.yaml
repos:
  - repo: https://github.com/miri-whl/miri-py
    rev: v0.1.0
    hooks:
      - id: miri-validate
```

## Development

```bash
git clone https://github.com/miri-whl/miri-py
cd miri-py
pip install -e .[dev]

# Run tests
pytest

# Run linting
black src tests
mypy src
flake8 src tests

# Build package
python -m build
```

## Contributing

We welcome contributions! Please see [CONTRIBUTING.md](CONTRIBUTING.md) for guidelines.

## License

MIT License - see [LICENSE](LICENSE) for details.

## Links

- **MIRI Standard**: https://github.com/miri-whl/miri-standard
- **Documentation**: https://miri-py.readthedocs.io
- **PyPI**: https://pypi.org/project/miri-py/
- **Issues**: https://github.com/miri-whl/miri-py/issues

---

**Status**: 🚧 Alpha - This project is in early development as part of the MIRI Standard initiative.
