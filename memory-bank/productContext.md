# Product Context: MIRI-py

## Why MIRI-py Exists

### The Agent-Package Integration Problem
Modern AI agents struggle to effectively consume Python packages due to lack of structured metadata. While humans can read documentation and examples, agents need machine-readable information about:
- **Capabilities**: What the package can do
- **Usage Patterns**: How to use it correctly  
- **Integration Points**: Where it fits in larger systems
- **Migration Paths**: How to upgrade or transition between versions

### Current State of Python Packaging
The Python ecosystem has excellent tooling for human developers but lacks agent-friendly features:
- **PyPI metadata** is basic and human-oriented
- **Documentation** is unstructured and varies widely
- **Examples** are scattered and inconsistent
- **API discovery** requires manual exploration

## Problems MIRI-py Solves

### 1. Metadata Generation Automation
**Problem**: Creating comprehensive agent metadata manually is time-consuming and error-prone.

**Solution**: MIRI-py analyzes source code, docstrings, and examples to automatically generate:
- `sdk-manifest.json` - Package capabilities and structure
- `usage-patterns.json` - Common usage scenarios and examples  
- `migration-guide.json` - Version transition information
- `api-graph.json` - Relationship mapping between components

### 2. Compliance Validation
**Problem**: No way to verify if a package meets MIRI Standard requirements.

**Solution**: Comprehensive validation engine that checks:
- Required metadata file presence and structure
- JSON schema compliance
- Documentation completeness
- Example code quality and coverage

### 3. Developer Experience
**Problem**: High barrier to entry for MIRI Standard adoption.

**Solution**: Beautiful CLI tools that make MIRI adoption effortless:
- `miri init` - Bootstrap MIRI compliance in existing projects
- `miri validate` - Check compliance with detailed feedback
- `miri generate` - Create metadata from source code
- Rich formatting with progress bars and helpful suggestions

## How MIRI-py Should Work

### Core User Workflows

#### New Project Creation
```bash
# Start with MIRI-compliant project structure
miri init my-agent-sdk --template=sdk
cd my-agent-sdk
# Project is pre-configured with MIRI metadata templates
```

#### Existing Project Integration  
```bash
# Add MIRI compliance to existing project
cd existing-project
miri init
# Analyzes project and creates appropriate metadata
miri validate --fix
# Auto-fixes common compliance issues
```

#### Continuous Integration
```bash
# In CI/CD pipeline
miri validate --strict
# Fails build if not MIRI compliant
miri generate --update
# Updates metadata based on code changes
```

### User Experience Goals

#### For Package Developers
- **Zero Friction**: MIRI adoption should be as easy as adding a dependency
- **Immediate Value**: Developers see benefits from improved discoverability
- **Incremental Adoption**: Can start with basic compliance and enhance over time
- **Beautiful Tooling**: CLI provides delightful experience with Rich formatting

#### For Agent Developers  
- **Reliable Metadata**: Can trust MIRI-py generated metadata for accuracy
- **Consistent Structure**: All MIRI-compliant packages follow same patterns
- **Rich Information**: Comprehensive data for intelligent package selection
- **Version Awareness**: Clear migration paths between package versions

## Success Indicators

### Adoption Metrics
- Number of packages using MIRI-py for validation
- GitHub stars and community engagement
- Integration into popular Python projects
- Mentions in agent development communities

### Quality Metrics
- Accuracy of generated metadata (agent feedback)
- Reduction in agent integration time
- Developer satisfaction scores
- Bug reports and resolution time

### Ecosystem Impact
- Contribution to MIRI Standard evolution
- Influence on Python packaging best practices
- Adoption by major package maintainers
- Integration with existing tools (Poetry, setuptools, etc.)

---
*This context guides all product decisions and feature prioritization.*
