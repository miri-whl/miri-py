# MIRI CLI Complete Reference

## Overview

The MIRI CLI provides comprehensive tooling for creating, validating, and building agent-ready Python packages. This reference covers all commands, options, and usage patterns.

---

## Command Structure

```
miri <command> [options] [arguments]
```

### Global Options

| Option | Short | Description | Default |
|--------|-------|-------------|---------|
| `--verbose` | `-v` | Enable verbose output | `false` |
| `--quiet` | `-q` | Suppress non-error output | `false` |
| `--help` | `-h` | Show help message | - |
| `--version` | - | Show version information | - |

---

## Commands

### 1. `miri init` - Project Initialization

Initialize MIRI Standard in existing projects.

#### Syntax
```bash
miri init [OPTIONS]
```

#### Options

| Option | Type | Description | Default |
|--------|------|-------------|---------|
| `--template` | choice | Project template (`basic`, `advanced`, `sdk`) | `basic` |
| `--force` | flag | Overwrite existing MIRI configuration | `false` |
| `--package-name` | string | Package name (auto-detected if not provided) | auto |
| `--compliance-level` | choice | Target compliance level (`minimal`, `partial`, `full`) | `partial` |

#### Examples

```bash
# Basic initialization
miri init

# Advanced template with full compliance
miri init --template=advanced --compliance-level=full

# Force overwrite existing configuration
miri init --force --package-name=my-package

# SDK template for library development
miri init --template=sdk --compliance-level=full
```

#### Generated Files

- Updates `pyproject.toml` with MIRI configuration
- Creates directory structure (`miri-metadata/`, `examples/`, etc.)
- Generates initial example files
- Sets up validation configuration

---

### 2. `miri generate` - Metadata Generation

Generate agent metadata from source code analysis.

#### Syntax
```bash
miri generate [OPTIONS]
```

#### Options

| Option | Type | Description | Default |
|--------|------|-------------|---------|
| `--force` | flag | Overwrite existing metadata files | `false` |
| `--output-dir` | path | Custom output directory for metadata | `miri-metadata` |
| `--manifest-only` | flag | Generate SDK manifest only | `false` |
| `--patterns-only` | flag | Generate usage patterns only | `false` |
| `--examples-index` | flag | Generate examples index only | `false` |
| `--from-tests` | flag | Extract patterns from test files | `false` |
| `--include-api-graph` | flag | Generate API relationship graph | `false` |
| `--analyze-complexity` | flag | Include complexity analysis | `false` |
| `--project-path` | path | Path to project directory | current directory |

#### Examples

```bash
# Generate all metadata files
miri generate

# Force regeneration of all files
miri generate --force

# Generate only SDK manifest
miri generate --manifest-only --force

# Include complexity analysis and API graph
miri generate --analyze-complexity --include-api-graph

# Extract patterns from test files
miri generate --from-tests --patterns-only

# Custom output directory
miri generate --output-dir=custom-metadata
```

#### Generated Files

| File | Purpose | Content |
|------|---------|---------|
| `sdk-manifest.json` | API surface documentation | Classes, functions, constants, types |
| `usage-patterns.json` | Code examples and patterns | Executable examples, best practices |
| `examples-index.json` | Examples catalog | Tutorial index, difficulty levels |
| `migration-guide.json` | Version migration info | Breaking changes, upgrade paths |

---

### 3. `miri build` - Enhanced Package Building

Build MIRI-enhanced wheel packages with integrated metadata.

#### Syntax
```bash
miri build [OPTIONS]
```

#### Options

| Option | Type | Description | Default |
|--------|------|-------------|---------|
| `--project-path` | path | Path to project directory | current directory |
| `--output-dir` | path | Output directory for built packages | `dist` |
| `--miri-suffix` | flag | Add '-miri' suffix to wheel filename | `true` |
| `--validate-first` | flag | Validate MIRI compliance before building | `false` |
| `--generate-metadata` | flag | Generate MIRI metadata before building | `true` |
| `--wheel-only` | flag | Build wheel only (skip sdist) | `true` |
| `--force` | flag | Force rebuild even if files exist | `false` |

#### Examples

```bash
# Basic MIRI-enhanced build
miri build

# Build with pre-validation
miri build --validate-first

# Custom output directory
miri build --output-dir=./packages

# Build without MIRI suffix
miri build --no-miri-suffix

# Include source distribution
miri build --no-wheel-only

# Skip metadata generation (use existing)
miri build --no-generate-metadata
```

#### Output Files

```
dist/
├── package-1.0.0-py3-none-any.whl        # Standard wheel
└── package-1.0.0-miri-py3-none-any.whl   # MIRI-enhanced wheel
```

---

### 4. `miri lint` - Package Validation

Comprehensive package validation and compliance checking.

#### Syntax
```bash
miri lint [PACKAGE_PATH] [OPTIONS]
```

#### Arguments

| Argument | Type | Description |
|----------|------|-------------|
| `PACKAGE_PATH` | path | Path to package file (.whl), directory, or installed package name |

#### Core Options

| Option | Type | Description | Default |
|--------|------|-------------|---------|
| `--enhanced` | flag | Enable enhanced reporting with detailed analysis | `false` |
| `--detailed` | flag | Show detailed validation results | `false` |
| `--focus` | string | Focus area (`errors`, `warnings`, `suggestions`, `all`) | `all` |
| `--format` | choice | Output format (`console`, `json`, `markdown`) | `console` |
| `--output` | path | Output file for results | stdout |
| `--ci` | flag | CI-friendly output (exit codes, minimal output) | `false` |

#### Validation Control

| Option | Type | Description | Default |
|--------|------|-------------|---------|
| `--scoring-method` | choice | Scoring method (`weighted`, `simple`, `strict`) | `weighted` |
| `--fail-under` | float | Fail if score is under threshold (0-100) | `0` |
| `--profile` | string | Validation profile name | `default` |
| `--categories` | list | Filter by categories (comma-separated) | all |
| `--rules` | list | Specific rules to run (comma-separated) | all |
| `--severity` | list | Filter by severity (`error`, `warning`, `info`) | all |
| `--tags` | list | Filter by tags (comma-separated) | all |

#### Wheel Discovery Options

| Option | Type | Description | Default |
|--------|------|-------------|---------|
| `--wheel-mode` | choice | Wheel discovery mode (`auto`, `skip`, `download`, `required`) | `auto` |
| `--installed-only` | flag | Validate installed package only (skip wheel discovery) | `false` |
| `--download-wheel` | flag | Download wheel if not found locally | `false` |
| `--wheel-cache-dir` | path | Directory for downloaded wheels | system cache |

#### External Tools

| Option | Type | Description | Default |
|--------|------|-------------|---------|
| `--no-external-tools` | flag | Skip external tool validation | `false` |
| `--tools` | list | Specific external tools to run | all available |

#### Examples

```bash
# Basic package validation
miri lint package.whl

# Enhanced validation with detailed output
miri lint package.whl --enhanced --detailed

# Validate installed package with wheel discovery
miri lint requests --wheel-mode=auto

# Download wheel if missing
miri lint some-package --download-wheel --wheel-cache-dir=.cache

# Category filtering
miri lint package.whl --categories=miri-metadata,wheel --severity=error

# Profile-based validation
miri lint package.whl --profile=agent-readiness

# Specific rules only
miri lint package.whl --rules=MIRI-001,MIRI-002,FILE-001

# CI mode with failure threshold
miri lint package.whl --ci --fail-under=75

# JSON output to file
miri lint package.whl --format=json --output=validation-report.json

# Skip external tools for faster validation
miri lint package.whl --enhanced --no-external-tools
```

#### Validation Profiles

| Profile | Description | Focus |
|---------|-------------|-------|
| `basic-compliance` | Essential requirements only | File structure, basic metadata |
| `agent-readiness` | AI agent compatibility | MIRI metadata, API documentation |
| `miri-full-compliance` | Complete MIRI validation | All MIRI standards |
| `pep-compliance` | Python PEP standards | PEP 427, 639, 621, 517/518 |
| `production-ready` | Production deployment | Security, performance, quality |

#### Rule Categories

| Category | Description | Example Rules |
|----------|-------------|---------------|
| `files` | File structure and presence | README, LICENSE, __init__.py |
| `wheel` | Wheel format and packaging | Structure, metadata, naming |
| `metadata` | Package metadata quality | pyproject.toml, METADATA |
| `miri-metadata` | MIRI-specific requirements | sdk-manifest.json, usage-patterns.json |
| `miri-api` | API documentation quality | Docstrings, type annotations |
| `miri-patterns` | Usage examples and patterns | Code examples, tutorials |

---

### 5. `miri validate` - Project Validation

Validate MIRI Standard compliance for projects.

#### Syntax
```bash
miri validate [OPTIONS]
```

#### Options

| Option | Type | Description | Default |
|--------|------|-------------|---------|
| `--strict` | flag | Use strict validation rules | `false` |
| `--output` | choice | Output format (`text`, `json`) | `text` |
| `--fix-auto` | flag | Automatically fix issues where possible | `false` |
| `--metadata-only` | flag | Validate metadata files only | `false` |
| `--schemas-only` | flag | Validate JSON schemas only | `false` |
| `--examples-only` | flag | Validate examples only | `false` |
| `--project-path` | path | Path to project directory | current directory |

#### Examples

```bash
# Basic project validation
miri validate

# Strict validation with auto-fixing
miri validate --strict --fix-auto

# Validate only metadata files
miri validate --metadata-only

# JSON output for CI
miri validate --output=json

# Validate specific project
miri validate --project-path=./my-project
```

---

### 6. `miri check` - Quick Compliance Check

Fast compliance check suitable for CI/CD pipelines.

#### Syntax
```bash
miri check [OPTIONS]
```

#### Options

| Option | Type | Description | Default |
|--------|------|-------------|---------|
| `--summary` | flag | Show summary only | `false` |
| `--ci` | flag | CI-friendly output format | `false` |
| `--project-path` | path | Path to project directory | current directory |

#### Examples

```bash
# Quick compliance check
miri check

# Summary output
miri check --summary

# CI mode
miri check --ci
```

#### Exit Codes

| Code | Meaning |
|------|---------|
| `0` | Compliant |
| `1` | Non-compliant |
| `2` | Validation error |

---

### 7. `miri validate-rules` - Rule System Validation

Validate and test the rule system itself.

#### Syntax
```bash
miri validate-rules [OPTIONS]
```

#### Options

| Option | Type | Description | Default |
|--------|------|-------------|---------|
| `--rules-dir` | path | Directory containing rule definitions | built-in |
| `--output-format` | choice | Output format (`console`, `json`) | `console` |
| `--check-schemas` | flag | Validate rule schemas | `true` |
| `--test-validators` | flag | Test validator implementations | `true` |

#### Examples

```bash
# Validate all built-in rules
miri validate-rules

# Validate custom rules directory
miri validate-rules --rules-dir=./custom-rules

# JSON output for analysis
miri validate-rules --output-format=json
```

---

## Advanced Usage Patterns

### Workflow Integration

#### Development Workflow
```bash
# 1. Set up MIRI in existing project
miri init --template=advanced

# 2. Generate initial metadata
miri generate --force

# 3. Validate compliance
miri lint . --enhanced

# 4. Build enhanced package
miri build --validate-first

# 5. Final validation
miri lint dist/*-miri-*.whl --enhanced
```

#### CI/CD Pipeline
```bash
# Fast compliance check for PR validation
miri check --ci

# Comprehensive validation for releases
miri lint . --profile=production-ready --fail-under=80 --format=json

# Build and validate enhanced packages
miri build --validate-first
miri lint dist/*.whl --enhanced --ci
```

### Filtering and Profiles

#### Category-Based Filtering
```bash
# MIRI-specific validation only
miri lint package.whl --categories=miri-metadata,miri-api,miri-patterns

# Structure and packaging focus
miri lint package.whl --categories=files,wheel,metadata

# Error-level issues only
miri lint package.whl --severity=error
```

#### Custom Profiles
```bash
# Agent readiness check
miri lint package.whl --profile=agent-readiness

# PEP compliance focus
miri lint package.whl --profile=pep-compliance

# Production deployment readiness
miri lint package.whl --profile=production-ready
```

### Wheel Discovery Modes

#### Automatic Discovery
```bash
# Try to find wheel automatically
miri lint installed_package --wheel-mode=auto

# Skip wheel discovery, validate installed package only
miri lint installed_package --wheel-mode=skip

# Require wheel to be found
miri lint installed_package --wheel-mode=required
```

#### Download Strategies
```bash
# Download wheel if not found locally
miri lint package_name --download-wheel

# Use custom cache directory
miri lint package_name --download-wheel --wheel-cache-dir=./wheels

# Force wheel discovery and download
miri lint package_name --wheel-mode=download --wheel-cache-dir=.cache
```

---

## Configuration Files

### pyproject.toml Integration

```toml
[tool.miri]
version = "1.0"
compliance = "full"

[tool.miri.metadata]
generate = true
output-dir = "miri-metadata"
validate-schemas = true
include-api-graph = false

[tool.miri.validation]
strict-mode = false
max-errors = 10
ignored-patterns = ["**/test_*.py"]

[tool.miri.build]
miri-suffix = true
validate-first = false
wheel-only = true

[tool.miri.profiles]
default = "miri-full-compliance"
ci = "basic-compliance"
```

### Environment Variables

| Variable | Description | Default |
|----------|-------------|---------|
| `MIRI_CONFIG_FILE` | Path to configuration file | `pyproject.toml` |
| `MIRI_CACHE_DIR` | Cache directory for downloads | system cache |
| `MIRI_RULES_DIR` | Custom rules directory | built-in |
| `MIRI_VERBOSE` | Enable verbose output | `false` |
| `MIRI_NO_COLOR` | Disable colored output | `false` |

---

## Exit Codes

| Code | Meaning | Commands |
|------|---------|----------|
| `0` | Success | All |
| `1` | General error | All |
| `2` | Invalid usage/arguments | All |
| `3` | File not found | `lint`, `validate`, `build` |
| `4` | Permission denied | `build`, `generate` |
| `5` | Validation failed | `lint`, `validate`, `check` |
| `130` | Interrupted by user (Ctrl+C) | All |

---

## Error Handling

### Common Error Messages

#### Generation Errors
```
Error: Package directory not found: /path/to/package
Solution: Verify the project path and ensure it contains a Python package

Error: No Python files found for analysis
Solution: Ensure the project contains .py files in the expected locations

Error: Failed to parse Python file: syntax_error.py
Solution: Fix syntax errors in the specified file
```

#### Validation Errors
```
Error: Invalid wheel file format
Solution: Ensure the file is a valid .whl file

Error: Rule definition schema validation failed
Solution: Check rule JSON files against the schema

Error: External tool 'twine' not found
Solution: Install missing tools: pip install twine pyroma pydistcheck check-wheel-contents
```

#### Build Errors
```
Error: Build failed with exit code 1
Solution: Check build dependencies and configuration

Error: MIRI metadata validation failed
Solution: Run 'miri validate' to identify and fix issues

Error: Insufficient permissions to write to output directory
Solution: Check write permissions for the output directory
```

### Troubleshooting

#### Performance Issues
```bash
# Skip external tools for faster validation
miri lint package.whl --no-external-tools

# Use specific categories only
miri lint package.whl --categories=miri-metadata

# Parallel processing (automatic for large projects)
export MIRI_MAX_WORKERS=8
```

#### Debug Mode
```bash
# Enable verbose output
miri lint package.whl --verbose

# Enable debug logging
export MIRI_LOG_LEVEL=DEBUG
miri lint package.whl
```

---

## Integration Examples

### Pre-commit Hook
```yaml
# .pre-commit-config.yaml
repos:
  - repo: local
    hooks:
      - id: miri-check
        name: MIRI Compliance Check
        entry: miri check --ci
        language: system
        pass_filenames: false
```

### Makefile Integration
```makefile
.PHONY: miri-generate miri-validate miri-build

miri-generate:
	miri generate --force

miri-validate:
	miri lint . --enhanced --fail-under=75

miri-build: miri-generate
	miri build --validate-first

miri-full: miri-generate miri-validate miri-build
	miri lint dist/*-miri-*.whl --enhanced
```

### GitHub Actions
```yaml
- name: MIRI Enhanced Build
  run: |
    miri generate --force
    miri build --validate-first
    miri lint dist/*-miri-*.whl --enhanced --format=json --output=miri-report.json

- name: Upload MIRI Report
  uses: actions/upload-artifact@v3
  with:
    name: miri-validation-report
    path: miri-report.json
```

---

This comprehensive CLI reference covers all aspects of the MIRI command-line interface. For the most up-to-date information and examples, visit the [miri-py documentation](https://github.com/miri-standard/miri-py).
