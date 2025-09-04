agent # MIRI Enhanced Packaging Specification

## Executive Summary

This document specifies the MIRI Enhanced Packaging system - a comprehensive approach to creating agent-ready Python packages through automated metadata generation, enhanced validation, and distinctive packaging workflows.

## Version Information

- **Specification Version**: 1.0
- **Implementation**: miri-py v2.4+
- **Status**: Proposed for MIRI Standard v2.5
- **Contributors**: MIRI Development Team

---

## 1. Overview

### 1.1 Purpose

The MIRI Enhanced Packaging system addresses the critical gap between traditional Python packaging and AI agent requirements by:

1. **Automated Metadata Generation**: Creating structured, machine-readable API documentation
2. **Comprehensive Validation**: Ensuring packages meet both PEP standards and agent discoverability requirements
3. **Enhanced Distribution**: Producing distinctively marked packages with embedded MIRI metadata
4. **Quality Assurance**: Multi-tier validation covering structure, compliance, and agent readiness

### 1.2 Goals

- **Agent Discoverability**: Enable AI agents to understand and use packages without human intervention
- **Standards Compliance**: Maintain full compatibility with existing Python packaging standards
- **Developer Experience**: Provide seamless integration into existing development workflows
- **Quality Assurance**: Comprehensive validation covering multiple dimensions of package quality

---

## 2. MIRI Metadata Structure

### 2.1 Directory Layout

```
package_root/
├── src/
│   └── package_name/
│       ├── __init__.py
│       ├── miri-metadata/           # ← New MIRI metadata directory
│       │   ├── sdk-manifest.json    # API surface documentation
│       │   ├── usage-patterns.json  # Code examples and patterns
│       │   ├── examples-index.json  # Examples catalog
│       │   └── migration-guide.json # Version migration info (optional)
│       └── ... (source code)
├── pyproject.toml
└── dist/
    ├── package-1.0.0-py3-none-any.whl        # Standard wheel
    └── package-1.0.0-miri-py3-none-any.whl   # MIRI-enhanced wheel
```

### 2.2 Metadata Files Specification

#### 2.2.1 SDK Manifest (`sdk-manifest.json`)

**Purpose**: Comprehensive API surface documentation for autonomous agents

**Schema**:
```json
{
  "schema_version": "1.0",
  "package_info": {
    "name": "package-name",
    "version": "1.0.0",
    "description": "Package description"
  },
  "api_index": {
    "classes": [...],
    "functions": [...],
    "constants": [...]
  },
  "quick_reference": {
    "most_used": [...],
    "entry_points": [...],
    "common_patterns": [...]
  },
  "error_handling": {
    "exceptions": [...],
    "error_codes": [...]
  },
  "configuration": {
    "environment_variables": [...],
    "config_files": [...]
  }
}
```

**Generated From**: AST analysis, docstring parsing, type annotations

#### 2.2.2 Usage Patterns (`usage-patterns.json`)

**Purpose**: Executable code examples and common usage patterns

**Schema**:
```json
{
  "schema_version": "1.0",
  "patterns": [
    {
      "name": "Basic Usage",
      "description": "Getting started with the package",
      "code": "...",
      "complexity": "beginner",
      "tags": ["quickstart", "basic"]
    }
  ],
  "integration_examples": [...],
  "best_practices": [...]
}
```

**Generated From**: Example extraction, test analysis, documentation parsing

#### 2.2.3 Examples Index (`examples-index.json`)

**Purpose**: Catalog of available examples and tutorials

**Schema**:
```json
{
  "schema_version": "1.0",
  "examples": [
    {
      "name": "Tutorial Name",
      "path": "examples/tutorial.py",
      "description": "Tutorial description",
      "difficulty": "intermediate",
      "concepts": ["async", "api"]
    }
  ],
  "tutorials": [...],
  "reference_implementations": [...]
}
```

**Generated From**: Examples directory scanning, metadata extraction

---

## 3. Enhanced Validation Framework

### 3.1 Four-Layer Validation Architecture

#### Layer 1: Standard WHL Compliance
- **External Tools Integration**: `twine check`, `pyroma`, `pydistcheck`, `check-wheel-contents`
- **PEP Compliance**: PEP 427 (Wheel), PEP 639 (License Clarity), PEP 621 (Metadata)
- **File Structure**: Required files (README, LICENSE), naming conventions
- **Packaging Standards**: Wheel format validation, metadata consistency

#### Layer 2: MIRI Standard Compliance
- **Metadata Presence**: MIRI files existence and schema validation
- **Content Quality**: API documentation completeness
- **Agent Readiness**: Machine-readable format compliance
- **Discovery Mechanisms**: Proper metadata exposure

#### Layer 3: SDK Quality Assessment
- **API Design**: Function signatures, type annotations
- **Documentation**: Docstring quality and coverage
- **Code Structure**: Module organization, import patterns
- **Testing**: Test coverage and quality indicators

#### Layer 4: Best Practices
- **Security**: Vulnerability scanning, safe coding patterns
- **Performance**: Code complexity analysis
- **Maintainability**: Code organization, dependency management
- **Accessibility**: Clear documentation, example availability

### 3.2 PEP Standards Validation

#### PEP 427 - Wheel Binary Package Format
- **Validation**: Wheel structure, naming convention, metadata files
- **Tools**: `check-wheel-contents`, internal wheel parser
- **Rationale**: Ensures packages can be installed reliably across environments

#### PEP 639 - Improving License Clarity
- **Validation**: License file presence, SPDX identifiers, metadata consistency
- **Tools**: `pyroma`, custom license validators
- **Rationale**: Critical for automated license compliance checking

#### PEP 621 - Storing Project Metadata in pyproject.toml
- **Validation**: Metadata completeness, field validation, cross-references
- **Tools**: `pydistcheck`, internal parsers
- **Rationale**: Standardized metadata enables better automation

#### PEP 517/518 - Build System Specification
- **Validation**: Build backend configuration, dependency specification
- **Tools**: `twine check`, build system validation
- **Rationale**: Reproducible builds across environments

---

## 4. Enhanced Packaging Workflow

### 4.1 Command Line Interface

#### Core Commands

```bash
# Generate MIRI metadata
miri generate [--force] [--output-dir DIR]

# Validate package compliance
miri lint package.whl [--enhanced] [--profile PROFILE]

# Build MIRI-enhanced packages
miri build [--miri-suffix] [--validate-first]

# Initialize MIRI in existing project
miri init [--template advanced]
```

#### Advanced Options

```bash
# Filtering and profiles
miri lint --categories=miri-metadata,wheel --severity=error
miri lint --profile=agent-readiness --rules=MIRI-001,MIRI-002

# Wheel discovery and analysis
miri lint installed_package --wheel-mode=auto
miri lint installed_package --download-wheel --wheel-cache-dir=.cache
```

### 4.2 Build Process Flow

```mermaid
graph TD
    A[Source Code] --> B[miri generate]
    B --> C[MIRI Metadata]
    C --> D[miri build]
    D --> E[Standard Wheel]
    D --> F[MIRI-Enhanced Wheel]
    F --> G[Validation]
    G --> H[Publication]

    I[External Package] --> J[miri lint]
    J --> K[Wheel Discovery]
    K --> L[Multi-tier Analysis]
    L --> M[Compliance Report]
```

### 4.3 Wheel Naming Convention

**Standard Wheel**: `package-1.0.0-py3-none-any.whl`
**MIRI-Enhanced Wheel**: `package-1.0.0-miri-py3-none-any.whl`

**Benefits**:
- Clear identification of MIRI-enhanced packages
- Maintains compatibility with existing tools
- Enables automated detection and processing
- Supports gradual adoption strategies

---

## 5. Quality Assurance Metrics

### 5.1 Scoring System

#### Overall Score Calculation
```
Overall Score = (
    Standard WHL (25%) +
    MIRI Compliance (35%) +
    SDK Quality (25%) +
    Best Practices (15%)
)
```

#### Compliance Levels
- **NONE** (0-25): Basic package, no MIRI compliance
- **PARTIAL** (26-60): Some MIRI features, needs improvement
- **FULL** (61-85): Good MIRI compliance, agent-usable
- **ENHANCED** (86-100): Excellent MIRI compliance, exemplary

### 5.2 Validation Rules Engine

#### Rule Categories
- **files**: File structure and presence
- **wheel**: Wheel format and packaging
- **metadata**: Package metadata quality
- **miri-metadata**: MIRI-specific requirements
- **miri-api**: API documentation quality
- **miri-patterns**: Usage examples and patterns

#### Rule Configuration
```json
{
  "rule_id": "MIRI-001",
  "name": "SDK Manifest Present",
  "category": "miri-metadata",
  "severity": "error",
  "applies_to": ["wheel", "installed", "source"],
  "description": "Package must include sdk-manifest.json",
  "check_type": "manifest_exists"
}
```

---

## 6. Agent Integration Patterns

### 6.1 Discovery Mechanisms

#### Package Detection
```python
# Agent code to detect MIRI packages
import importlib.metadata as metadata

def is_miri_enhanced(package_name):
    try:
        dist = metadata.distribution(package_name)
        files = dist.files or []
        return any('miri-metadata' in str(f) for f in files)
    except:
        return False
```

#### Metadata Access
```python
# Agent code to access MIRI metadata
import json
from pathlib import Path

def load_miri_manifest(package_name):
    import package_name
    base_path = Path(package_name.__file__).parent
    manifest_path = base_path / 'miri-metadata' / 'sdk-manifest.json'

    if manifest_path.exists():
        return json.loads(manifest_path.read_text())
    return None
```

### 6.2 Usage Pattern Integration

#### Automated Code Generation
```python
# Agent using patterns for code generation
manifest = load_miri_manifest('weather_api')
patterns = manifest.get('usage_patterns', [])

for pattern in patterns:
    if pattern['tags'] and 'quickstart' in pattern['tags']:
        # Use this pattern for initial implementation
        return pattern['code']
```

---

## 7. Implementation Status

### 7.1 Completed Features

✅ **MIRI Metadata Generation**
- SDK manifest generation from AST analysis
- Usage patterns extraction
- Examples index creation
- Automatic schema validation

✅ **Enhanced Validation Framework**
- Four-layer validation architecture
- Rule-based validation engine
- External tools integration
- PEP standards compliance checking

✅ **Enhanced Packaging**
- MIRI-enhanced wheel creation
- Distinctive naming convention
- Automated build workflows
- Quality assurance reporting

✅ **Wheel Discovery System**
- Pip cache integration
- Dist-info analysis
- Download strategies
- Multi-source validation

### 7.2 In Development

🔄 **Advanced Features**
- Real-time validation feedback
- IDE integration plugins
- Automated dependency analysis
- Performance benchmarking

🔄 **Ecosystem Integration**
- PyPI metadata enhancement
- CI/CD pipeline templates
- Documentation generators
- Testing frameworks

### 7.3 Planned Enhancements

📋 **Future Roadmap**
- Machine learning model integration
- Automated example generation
- Cross-package relationship mapping
- Performance optimization profiles

---

## 8. Adoption Strategy

### 8.1 Backward Compatibility

**Principle**: Zero breaking changes to existing workflows

**Implementation**:
- MIRI metadata is additive only
- Standard wheels remain unchanged
- Existing tools continue to work
- Progressive enhancement approach

### 8.2 Migration Path

#### Phase 1: Basic Integration
```bash
# Add MIRI to existing project
cd your-project
miri init
miri generate
```

#### Phase 2: Enhanced Validation
```bash
# Validate existing packages
miri lint your-package.whl --enhanced
```

#### Phase 3: MIRI-Enhanced Distribution
```bash
# Create MIRI-enhanced packages
miri build --miri-suffix
```

### 8.3 Ecosystem Benefits

#### For Package Authors
- **Improved Discoverability**: Better package visibility
- **Quality Assurance**: Comprehensive validation
- **Documentation**: Automated API documentation
- **Standards Compliance**: Multi-PEP validation

#### For Package Users
- **Better Discovery**: Enhanced search and filtering
- **Quality Indicators**: Clear quality metrics
- **Usage Examples**: Ready-to-use code patterns
- **Compatibility**: Reliable dependency information

#### For AI Agents
- **Structured Metadata**: Machine-readable package information
- **Usage Patterns**: Executable code examples
- **API Discovery**: Comprehensive function/class mapping
- **Error Handling**: Structured exception information

---

## 9. Technical Specifications

### 9.1 File Formats

#### JSON Schema Versions
- **sdk-manifest.json**: Schema v1.0
- **usage-patterns.json**: Schema v1.0
- **examples-index.json**: Schema v1.0
- **migration-guide.json**: Schema v1.0 (optional)

#### Encoding Standards
- **Character Encoding**: UTF-8
- **Line Endings**: LF (Unix-style)
- **Indentation**: 2 spaces
- **Maximum File Size**: 10MB per metadata file

### 9.2 Performance Characteristics

#### Generation Performance
- **Small Package** (<100 files): <5 seconds
- **Medium Package** (<1000 files): <30 seconds
- **Large Package** (>1000 files): <2 minutes

#### Validation Performance
- **Basic Validation**: <10 seconds
- **Enhanced Validation**: <60 seconds
- **Full Analysis**: <5 minutes

#### Size Impact
- **Metadata Overhead**: 50-500KB typical
- **Wheel Size Increase**: <5% for most packages
- **Build Time Increase**: 10-30% typical

---

## 10. Standards Compliance Matrix

| Standard | Compliance Level | Validation Method | Tools Used |
|----------|------------------|-------------------|------------|
| PEP 427 (Wheel) | ✅ Full | Structure + Content | check-wheel-contents |
| PEP 639 (License) | ✅ Full | Metadata + Files | pyroma, custom |
| PEP 621 (Metadata) | ✅ Full | Schema validation | pydistcheck |
| PEP 517/518 (Build) | ✅ Full | Build system check | twine |
| PEP 8 (Style) | 🔄 Optional | Code analysis | ruff, black |
| PEP 257 (Docstrings) | 🔄 Optional | Documentation check | custom |
| PEP 484 (Type Hints) | 🔄 Optional | Type annotation check | mypy |

---

## 11. Conclusion

The MIRI Enhanced Packaging specification provides a comprehensive framework for creating AI agent-ready Python packages while maintaining full compatibility with existing Python packaging standards. This specification enables:

1. **Seamless Integration** into existing development workflows
2. **Comprehensive Quality Assurance** through multi-tier validation
3. **Enhanced Discoverability** for both humans and AI agents
4. **Standards Compliance** with established Python PEPs
5. **Future-Proof Architecture** supporting ecosystem evolution

The implementation in miri-py demonstrates the practical viability of this approach and provides a reference implementation for the broader Python packaging ecosystem.

---

## Appendix A: Complete Command Reference

### A.1 Generation Commands
```bash
# Basic metadata generation
miri generate

# Force regeneration
miri generate --force

# Custom output directory
miri generate --output-dir custom-dir

# Generate specific files only
miri generate --manifest-only
miri generate --patterns-only
miri generate --examples-index
```

### A.2 Validation Commands
```bash
# Basic validation
miri lint package.whl

# Enhanced validation with all features
miri lint package.whl --enhanced

# Validate installed packages
miri lint package_name --wheel-mode=auto

# Category filtering
miri lint package.whl --categories=miri-metadata,wheel

# Severity filtering
miri lint package.whl --severity=error,warning

# Profile-based validation
miri lint package.whl --profile=agent-readiness
```

### A.3 Build Commands
```bash
# Basic MIRI-enhanced build
miri build

# Build with validation
miri build --validate-first

# Custom output directory
miri build --output-dir ./packages

# Skip MIRI suffix
miri build --no-miri-suffix

# Wheel only (no source distribution)
miri build --wheel-only
```

### A.4 Project Commands
```bash
# Initialize MIRI in existing project
miri init

# Advanced template
miri init --template=advanced

# Force overwrite existing config
miri init --force

# Custom compliance level
miri init --compliance-level=full
```

---

## Appendix B: Example Configurations

### B.1 pyproject.toml Integration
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
```

### B.2 Validation Profile Example
```json
{
  "profile": {
    "name": "Agent Readiness",
    "description": "Validation profile for AI agent compatibility",
    "version": "1.0",
    "applies_to": ["wheel", "installed", "source"],
    "categories": ["miri-metadata", "miri-api", "miri-patterns"],
    "tags": ["agent-readiness", "miri-compliance"]
  },
  "rules": [
    "MIRI-001", "MIRI-002", "MIRI-003",
    "API-001", "API-002",
    "PATTERN-001", "PATTERN-002"
  ]
}
```

---

*This specification is part of the MIRI Standard proposal for Python packaging enhancement. For the latest version and updates, visit: https://github.com/miri-standard/miri-py*
