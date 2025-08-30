# Technical Context: MIRI-py

## Technology Stack

### Core Dependencies
- **Python 3.8+**: Minimum version for broad compatibility
- **Click 8.0+**: Command-line interface framework
- **Rich 13.0+**: Terminal formatting and progress indicators
- **rich-click 1.6+**: Enhanced Click help with Rich formatting
- **Pydantic 1.8+**: Data validation and serialization
- **jsonschema 4.0+**: JSON Schema validation for metadata files

### Development Dependencies
- **Poetry**: Dependency management and virtual environment
- **pytest 7.0+**: Testing framework with fixtures and parametrization
- **pytest-cov 4.0+**: Test coverage reporting
- **pytest-mock 3.0+**: Mocking utilities for unit tests
- **black 22.0+**: Code formatting
- **mypy 1.0+**: Static type checking
- **flake8 5.0+**: Linting and style checking
- **isort 5.0+**: Import sorting

### Optional Dependencies
- **Sphinx**: Documentation generation (docs group)
- **FastAPI + Uvicorn**: Development server capabilities (server group)
- **pre-commit**: Git hooks for code quality

## Development Environment Setup

### Poetry Configuration
```toml
[tool.poetry]
name = "miri-py"
version = "0.1.0"
description = "CLI tools and libraries for MIRI Standard Python package validation and generation."

[tool.poetry.dependencies]
python = ">=3.8,<4.0"
# Core runtime dependencies

[tool.poetry.group.dev.dependencies]
# Development and testing tools

[tool.poetry.group.docs.dependencies]  
# Documentation generation

[tool.poetry.group.server.dependencies]
# Optional server capabilities
```

### Virtual Environment
- **Location**: `.venv/` in project root
- **Activation**: Automatic with Poetry commands
- **Isolation**: Complete dependency isolation from system Python
- **Reproducibility**: `poetry.lock` ensures consistent environments

### Build System
- **Backend**: `poetry-core` (PEP 517 compliant)
- **Entry Points**: `miri` CLI command via `poetry.scripts`
- **Distribution**: Wheel and source distributions via `poetry build`

## Development Workflow

### Makefile Organization
```
Makefile              # Main entry point, includes all .mk files
make/
├── install.mk        # Poetry installation targets
├── test.mk          # Testing and coverage
├── lint.mk          # Code quality and formatting  
├── build.mk         # Building and distribution
├── docs.mk          # Documentation generation
└── clean.mk         # Cleanup operations
```

### Key Make Targets
```bash
# Installation
make install          # Install all dependencies
make install-dev      # Install with dev dependencies
make install-docs     # Install with docs dependencies

# Testing  
make test-unit        # Run unit tests only
make test-integration # Run integration tests only
make test-all         # Run all tests with coverage
make test-watch       # Continuous testing

# Code Quality
make format           # Format code with black + isort
make type-check       # Static type checking with mypy
make lint             # Full linting suite
make security-check   # Security scanning with bandit

# Build
make build           # Build wheel and sdist
make build-wheel     # Build wheel only
make check-dist      # Validate distribution
```

## Code Quality Standards

### Formatting Configuration
```toml
[tool.black]
line-length = 88
target-version = ['py38']
include = '\.pyi?$'

[tool.isort]
profile = "black"
multi_line_output = 3
```

### Type Checking
```toml
[tool.mypy]
python_version = "3.8"
warn_return_any = true
disallow_untyped_defs = true
check_untyped_defs = true
strict_equality = true
```

### Testing Configuration
```toml
[tool.pytest.ini_options]
minversion = "7.0"
addopts = "-ra -q --strict-markers --strict-config"
testpaths = ["tests"]
markers = [
    "slow: marks tests as slow",
    "integration: marks tests as integration tests", 
    "cli: marks tests as CLI tests",
    "unit: marks tests as unit tests"
]
```

## Technical Constraints

### Python Version Compatibility
- **Minimum**: Python 3.8 (EOL April 2024)
- **Target**: Python 3.8-3.12 support
- **Rationale**: Balance between modern features and broad compatibility
- **Testing**: CI matrix across all supported versions

### Performance Requirements
- **CLI Responsiveness**: Commands should complete in <2 seconds for typical projects
- **Memory Usage**: Reasonable memory consumption for large codebases
- **Scalability**: Handle projects with 1000+ Python files efficiently

### Platform Support
- **Primary**: macOS, Linux (Ubuntu/Debian, RHEL/CentOS)
- **Secondary**: Windows (via WSL or native Python)
- **CI/CD**: GitHub Actions with matrix testing

## Integration Points

### MIRI Standard Repository
- **Location**: `/Users/bishop/work/patitur/code/miri/miri-standard`
- **Schemas**: JSON Schema definitions for validation
- **Examples**: Reference implementations and test cases
- **Specification**: Authoritative MIRI Standard documentation

### Python Packaging Ecosystem
- **PyPI**: Distribution and discovery
- **setuptools**: Build system compatibility
- **pip**: Installation compatibility
- **wheel**: Binary distribution format

### Development Tools Integration
- **VS Code**: Workspace settings for consistent experience
- **Git**: Version control with conventional commits
- **GitHub**: Repository hosting, issues, CI/CD
- **pre-commit**: Automated code quality checks

## Security Considerations

### Code Analysis Safety
- **AST Parsing**: Safe static analysis, no code execution
- **File System**: Restricted to project directory scope
- **Dependencies**: Regular security scanning with `bandit`
- **Input Validation**: Strict validation of all user inputs

### Distribution Security
- **Signing**: Package signing for PyPI distribution
- **Dependencies**: Pinned versions in `poetry.lock`
- **Vulnerability Scanning**: Automated dependency vulnerability checks
- **Supply Chain**: Minimal dependency tree to reduce attack surface

## Future Technical Considerations

### Extensibility
- **Plugin System**: Interface for custom validators and generators
- **Configuration**: Flexible configuration system for project-specific needs
- **API Stability**: Semantic versioning with clear deprecation policies

### Performance Optimization
- **Caching**: Intelligent caching of analysis results
- **Parallelization**: Multi-threaded processing for large projects
- **Incremental Analysis**: Only re-analyze changed files

### Integration Expansion
- **IDE Plugins**: VS Code, PyCharm extensions
- **CI/CD**: GitHub Actions, GitLab CI templates
- **Package Managers**: Direct integration with Poetry, pipenv

---
*This technical foundation enables reliable, maintainable, and extensible MIRI Standard tooling.*
