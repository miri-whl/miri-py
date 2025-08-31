# MIRI-py Developer Documentation

Welcome to the **MIRI-py Developer Documentation** - the comprehensive internal documentation for developers working on the MIRI Standard Python implementation.

!!! info "Internal Documentation"
    This documentation is for **internal developers** working on the miri-py system itself. For end-user documentation, see the main project README and user guides (coming in Phase 3).

## What is MIRI-py?

MIRI-py is the reference implementation of the **MIRI Standard** (Machine-Readable Interface Representation and Intelligence) - a comprehensive standard for structured metadata and API documentation that enhances AI-assisted development.

## Quick Navigation

### 🏗️ Project Overview
- **[Architecture](project/architecture.md)** - System architecture and design principles
- **[Directory Structure](project/directory-structure.md)** - Complete project layout and organization
- **[Development Phases](project/development-phases.md)** - Current development roadmap and phases
- **[Memory Bank System](project/memory-bank.md)** - Project documentation and planning system

### 🛠️ Development
- **[Getting Started](development/getting-started.md)** - Set up your development environment
- **[Code Standards](development/code-standards.md)** - Coding standards and best practices
- **[Testing Strategy](development/testing-strategy.md)** - Testing approach and guidelines
- **[Build System](development/build-system.md)** - Makefile targets and build processes

### 🔧 Core Components
- **[CLI System](components/cli-system.md)** - Command-line interface implementation
- **[Core Engine](components/core-engine.md)** - Analysis and generation engine
- **[Parsers](components/parsers.md)** - AST, docstring, and example parsers
- **[Builders](components/builders.md)** - Metadata file builders
- **[Constants System](components/constants-system.md)** - Centralized constants management

### 🧪 Validation Frameworks
- **[Real-World Validation](validation/real-world-validation.md)** - Phase 2.5 validation framework
- **[Agent Quality Testing](validation/agent-quality-testing.md)** - Phase 2.6 AI agent benchmarking
- **[Independent Framework Design](validation/independent-framework-design.md)** - Standalone validation architecture

## Current Project Status

### Phase 2: Core Functionality ✅ COMPLETE
All core functionality has been implemented and tested:

- ✅ **CLI System**: Rich command-line interface with `init`, `validate`, and `generate` commands
- ✅ **Core Analysis Engine**: AST parsing, docstring analysis, and code structure extraction
- ✅ **Metadata Builders**: Generate all MIRI Standard files (manifest, patterns, migration guides)
- ✅ **Validation System**: Schema validation and compliance checking
- ✅ **Testing Framework**: Comprehensive unit and integration tests (75% coverage)

### Phase 2.5: Real-World Validation 📋 PLANNED
Independent validation framework for testing with real services:

- 🎯 **Self-Validation**: Ensure miri-py itself is MIRI-compliant
- 🎯 **Build Pipeline Integration**: Standard WHL → MIRI WHL enhancement
- 🎯 **FastAPI Services**: Simple services for SDK generation testing
- 🎯 **Quality Comparison**: Quantify improvements in MIRI-enhanced packages

### Phase 2.6: Agent Quality Testing 📋 PLANNED
AI agent benchmarking framework:

- 🎯 **Multi-Model Testing**: Claude, GPT, Gemini, local models
- 🎯 **Statistical Analysis**: Rigorous quality improvement measurement
- 🎯 **Reproducible Benchmarks**: Standardized testing scenarios

## Key Features

### 🎯 MIRI Standard Implementation
- Complete implementation of MIRI Standard specification
- Schema validation for all metadata files
- Self-compliance validation (miri-py validates itself)

### 🚀 Rich CLI Experience
- Beautiful terminal output with Rich formatting
- Comprehensive help and error messages
- Progress indicators and status reporting

### 🔍 Comprehensive Analysis
- AST-based Python code analysis
- Multi-format docstring parsing (Google, NumPy, Sphinx)
- Example code extraction and validation
- Dependency and complexity analysis

### 🏗️ Modular Architecture
- Clean separation of concerns
- Extensible plugin architecture
- Type-safe implementation with Pydantic
- Comprehensive error handling

## Development Principles

### Code Quality
- **Type Safety**: Full type annotations with mypy validation
- **Testing**: Comprehensive unit and integration tests
- **Documentation**: Rich docstrings and inline documentation
- **Standards**: PEP 8 compliance with Black formatting

### Architecture
- **Modularity**: Clean component separation
- **Extensibility**: Plugin-based architecture
- **Performance**: Efficient AST parsing and analysis
- **Reliability**: Robust error handling and validation

### Developer Experience
- **Rich CLI**: Beautiful terminal interface
- **Clear Errors**: Actionable error messages with suggestions
- **Comprehensive Docs**: Internal and external documentation
- **Easy Setup**: Simple development environment setup

## Getting Started

1. **Set up your environment**: See [Getting Started](development/getting-started.md)
2. **Understand the architecture**: Review [Architecture](project/architecture.md)
3. **Explore the codebase**: Check [Directory Structure](project/directory-structure.md)
4. **Run the tests**: Follow [Testing Strategy](development/testing-strategy.md)
5. **Make changes**: Follow [Code Standards](development/code-standards.md)

## Contributing

This is internal developer documentation. For contribution guidelines, see [Contributing](guides/contributing.md).

---

**Last Updated**: December 2024
**Project Phase**: Phase 2 Complete, Phase 2.5 Planning
**Test Coverage**: 75% (218/218 tests passing)
**Documentation Coverage**: In Progress
