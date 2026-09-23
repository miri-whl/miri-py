# Getting Started

This guide will help you set up your development environment and start contributing to miri-py.

## Prerequisites

### System Requirements
- **Python**: 3.8 or higher
- **Poetry**: Latest version for dependency management
- **Git**: For version control
- **Make**: For build system (usually pre-installed on macOS/Linux)

### Recommended Tools
- **VS Code**: With Python extension for best development experience
- **Docker**: For validation framework testing (Phase 2.5+)
- **Rich terminal**: For best CLI experience (iTerm2, Windows Terminal, etc.)

## Quick Setup

### 1. Clone the Repository

```bash
git clone https://github.com/miri-whl/miri-py.git
cd miri-py
```

### 2. Set Up Development Environment

```bash
# Install dependencies and set up environment
make setup

# Activate the virtual environment
poetry shell
```

The `make setup` command will:
- Create a fresh virtual environment
- Install all dependencies (including dev dependencies)
- Set up pre-commit hooks
- Configure the development environment

### 3. Verify Installation

```bash
# Run tests to ensure everything is working
make test

# Check code quality
make lint

# Try the CLI
poetry run miri --help
```

### 4. Build Documentation (Optional)

```bash
# Install documentation dependencies
make docs-setup

# Serve documentation locally
make docs-serve
```

Visit `http://localhost:8000` to view the documentation.

## Development Workflow

### Daily Development

```bash
# Start your development session
poetry shell

# Make your changes...

# Run tests frequently
make test-unit  # Fast unit tests
make test       # All tests

# Check code quality
make lint       # Linting and formatting
make type-check # Type checking with mypy

# Before committing
make qa         # Full quality assurance check
```

### Pre-commit Hooks

Pre-commit hooks are automatically installed and will run:
- **Black**: Code formatting
- **Ruff**: Linting and import sorting
- **MyPy**: Type checking
- **Tests**: Quick smoke tests

If hooks fail, fix the issues and commit again.

### Testing Strategy

```bash
# Unit tests (fast, isolated)
make test-unit

# Integration tests (slower, end-to-end)
make test-integration

# Specific test files
pytest tests/unit/cli/test_init.py -v

# Test with coverage
make test-coverage

# Watch mode for TDD
pytest --watch tests/unit/
```

## Project Structure Overview

```
miri-py/
├── src/miri_py/           # Main source code
│   ├── cli/              # Command-line interface
│   ├── core/             # Core analysis engine
│   ├── parsers/          # Code analysis parsers
│   ├── builders/         # Metadata builders
│   └── constants/        # Centralized constants
├── tests/                # Test suite
│   ├── unit/            # Unit tests
│   └── integration/     # Integration tests
├── docs/                # Developer documentation
├── memory-bank/         # Project planning docs
├── make/                # Modular build system
└── validation-frameworks/ # Independent validation (Phase 2.5+)
```

## Key Development Commands

### Build System
```bash
make help           # Show all available commands
make setup          # Set up development environment
make clean          # Clean build artifacts
make build          # Build the package
```

### Code Quality
```bash
make lint           # Run all linting tools
make format         # Format code with Black
make type-check     # Type checking with MyPy
make qa             # Full quality assurance
```

### Testing
```bash
make test           # Run all tests
make test-unit      # Unit tests only
make test-integration # Integration tests only
make test-coverage  # Tests with coverage report
make test-watch     # Watch mode for TDD
```

### Documentation
```bash
make docs-serve     # Serve docs locally
make docs-build     # Build documentation
make docs-clean     # Clean docs artifacts
```

## Understanding the Codebase

### Core Components

1. **CLI System** (`src/miri_py/cli/`)
   - Rich-based command-line interface
   - Commands: `init`, `validate`, `generate`
   - Context management and error handling

2. **Core Engine** (`src/miri_py/core/`)
   - Analysis orchestration
   - Metadata generation
   - Validation and compliance checking

3. **Parsers** (`src/miri_py/parsers/`)
   - AST-based code analysis
   - Docstring parsing (multiple formats)
   - Example extraction and validation

4. **Builders** (`src/miri_py/builders/`)
   - MIRI metadata file generation
   - Template-based output generation
   - Schema compliance

### Data Flow

```mermaid
graph LR
    A[Source Code] --> B[Parsers]
    B --> C[Core Engine]
    C --> D[Builders]
    D --> E[MIRI Metadata]
    E --> F[Validators]
    F --> G[Compliance Report]
```

### Key Patterns

1. **Pydantic Models**: All data structures use Pydantic for validation
2. **Rich CLI**: Beautiful terminal output with progress indicators
3. **Type Safety**: 100% type annotations with mypy validation
4. **Error Handling**: Structured exceptions with helpful messages
5. **Testing**: Comprehensive unit and integration tests

## Common Development Tasks

### Adding a New CLI Command

1. Create command file in `src/miri_py/cli/`
2. Add command constants to `src/miri_py/constants/cli.py`
3. Register command in `src/miri_py/cli/main.py`
4. Add tests in `tests/unit/cli/`
5. Update documentation

### Adding a New Parser

1. Create parser class in `src/miri_py/parsers/`
2. Implement required interface from `src/miri_py/core/protocols.py`
3. Add parser to core engine integration
4. Add comprehensive tests
5. Update documentation

### Adding a New Builder

1. Create builder class in `src/miri_py/builders/`
2. Define output schema in `src/miri_py/schemas/`
3. Add template if needed in `src/miri_py/templates/`
4. Integrate with generation pipeline
5. Add tests and documentation

## Debugging and Troubleshooting

### Common Issues

#### Import Errors
```bash
# Ensure you're in the poetry shell
poetry shell

# Reinstall dependencies
poetry install
```

#### Test Failures
```bash
# Run specific failing test with verbose output
pytest tests/unit/path/to/test.py::test_function -v -s

# Check test coverage
make test-coverage
```

#### Type Checking Issues
```bash
# Run mypy with detailed output
poetry run mypy src/miri_py/ --show-error-codes

# Check specific file
poetry run mypy src/miri_py/core/analyzer.py
```

### Debugging Tools

#### Rich Console Debugging
```python
from rich.console import Console
console = Console()

# Debug print with syntax highlighting
console.print(data, style="bold blue")

# Pretty print complex objects
console.print_json(json_data)
```

#### Pytest Debugging
```bash
# Drop into debugger on failure
pytest --pdb

# Stop on first failure
pytest -x

# Verbose output
pytest -v -s
```

### Performance Profiling

```bash
# Profile CLI commands
python -m cProfile -o profile.stats -m miri_py.cli.main validate

# Analyze profile
python -c "import pstats; pstats.Stats('profile.stats').sort_stats('cumulative').print_stats(20)"
```

## Contributing Guidelines

### Code Style
- **Black**: Automatic code formatting (88 character line length)
- **Ruff**: Linting and import sorting
- **Type Hints**: Required for all public functions and methods
- **Docstrings**: Google-style docstrings for all public APIs

### Commit Messages
```
feat: add new AST parser functionality
fix: resolve docstring parsing edge case
docs: update getting started guide
test: add integration tests for CLI
refactor: improve error handling in validators
```

### Pull Request Process
1. Create feature branch from `main`
2. Make changes with tests
3. Ensure all quality checks pass
4. Update documentation if needed
5. Submit PR with clear description

### Testing Requirements
- **Unit Tests**: Required for all new functionality
- **Integration Tests**: Required for CLI and end-to-end features
- **Coverage**: Maintain 90%+ coverage for new code
- **Type Safety**: All code must pass mypy validation

## Getting Help

### Documentation
- **Internal Docs**: This documentation site
- **API Reference**: Auto-generated from docstrings
- **Memory Bank**: Project planning and architecture docs

### Communication
- **Issues**: GitHub issues for bugs and feature requests
- **Discussions**: GitHub discussions for questions and ideas
- **Code Review**: Pull request reviews and feedback

### Resources
- **MIRI Standard**: Official specification
- **Python Best Practices**: PEP 8, typing, testing
- **Rich Documentation**: For CLI development
- **Pydantic Documentation**: For data modeling

## Next Steps

1. **Explore the Codebase**: Start with `src/miri_py/cli/main.py`
2. **Run the Tests**: Understand the test patterns
3. **Try the CLI**: Use `miri --help` and explore commands
4. **Read the Architecture**: Understand the system design
5. **Pick an Issue**: Find a good first issue to work on

Welcome to the miri-py development team! 🎉
