# Directory Structure

This document provides a comprehensive overview of the miri-py project directory structure and organization.

## Project Root Structure

```
miri-py/                                    # Project root
├── src/miri_py/                           # Main source code
├── tests/                                 # Test suite
├── docs/                                  # Developer documentation (MkDocs)
├── memory-bank/                           # Project planning and documentation
├── validation-frameworks/                 # 🆕 Independent validation systems (Phase 2.5+)
├── make/                                  # Modular Makefile system
├── scripts/                               # Utility scripts
├── assets/                                # Project assets (logos, images)
├── pyproject.toml                         # Project configuration
├── Makefile                               # Main build system
└── README.md                              # Project overview
```

## Source Code Structure (`src/miri_py/`)

### Core Implementation
```
src/miri_py/
├── __init__.py                            # Package initialization
├── cli/                                   # Command-line interface
│   ├── __init__.py
│   ├── main.py                           # Main CLI entry point
│   ├── init.py                           # 'miri init' command
│   ├── validate.py                       # 'miri validate' command
│   └── generate.py                       # 'miri generate' command
├── core/                                  # Core analysis and generation engine
│   ├── __init__.py
│   ├── models.py                         # Pydantic data models
│   ├── types.py                          # Type definitions
│   ├── protocols.py                      # Interface definitions
│   ├── analyzer.py                       # Main analysis orchestrator
│   ├── generator.py                      # Metadata generation orchestrator
│   ├── validator.py                      # MIRI compliance validator
│   ├── schema_loader.py                  # JSON schema loading and validation
│   └── templates.py                      # Template management
├── parsers/                               # Code analysis parsers
│   ├── __init__.py
│   ├── ast_parser.py                     # AST-based Python code analysis
│   ├── docstring_parser.py               # Multi-format docstring parsing
│   └── example_extractor.py              # Code example extraction
├── builders/                              # MIRI metadata file builders
│   ├── __init__.py
│   ├── manifest_builder.py               # sdk-manifest.json builder
│   ├── patterns_builder.py               # usage-patterns.json builder
│   └── migration_builder.py              # migration-guide.json builder
├── constants/                             # Centralized constants management
│   ├── __init__.py
│   ├── cli.py                            # CLI-related constants
│   ├── config.py                         # Configuration constants
│   ├── errors.py                         # Error messages and codes
│   ├── files.py                          # File paths and extensions
│   ├── metadata.py                       # MIRI metadata field names
│   └── validation.py                     # Validation constants
├── schemas/                               # MIRI Standard JSON schemas
│   ├── sdk-manifest-v1.json              # SDK manifest schema
│   ├── usage-patterns-v1.json            # Usage patterns schema
│   ├── migration-guide-v1.json           # Migration guide schema
│   └── api-graph-v1.json                 # API graph schema
├── templates/                             # File generation templates
├── docs/                                  # Internal documentation templates
└── examples/                              # Example usage and test cases
    └── use_cases/                         # Real-world use case examples
```

## Test Structure (`tests/`)

### Comprehensive Test Suite
```
tests/
├── __init__.py
├── unit/                                  # Unit tests (isolated component testing)
│   ├── __init__.py
│   ├── cli/                              # CLI command testing
│   │   ├── __init__.py
│   │   ├── test_cli_main.py              # Main CLI functionality
│   │   ├── test_init.py                  # 'miri init' command tests
│   │   ├── test_validate.py              # 'miri validate' command tests
│   │   └── test_generate.py              # 'miri generate' command tests
│   ├── core/                             # Core engine testing
│   │   ├── __init__.py
│   │   ├── test_analyzer.py              # Analysis engine tests
│   │   ├── test_generator.py             # Generation engine tests
│   │   ├── test_validator.py             # Validation engine tests
│   │   ├── test_schema_loader.py         # Schema loading tests
│   │   └── test_templates.py             # Template system tests
│   ├── parsers/                          # Parser testing
│   │   ├── __init__.py
│   │   ├── test_ast_parser.py            # AST parser tests
│   │   ├── test_docstring_parser.py      # Docstring parser tests
│   │   └── test_example_extractor.py     # Example extraction tests
│   └── builders/                         # Builder testing
│       ├── __init__.py
│       ├── test_manifest_builder.py      # Manifest builder tests
│       ├── test_patterns_builder.py      # Patterns builder tests
│       └── test_migration_builder.py     # Migration builder tests
└── integration/                           # Integration tests (end-to-end)
    ├── __init__.py
    ├── test_cli.py                       # Full CLI integration tests
    └── test_full_pipeline.py             # Complete pipeline tests
```

## Documentation Structure (`docs/`)

### MkDocs Developer Documentation
```
docs/
├── index.md                               # Documentation homepage
├── project/                               # Project overview documentation
│   ├── architecture.md                   # System architecture
│   ├── directory-structure.md            # This file
│   ├── development-phases.md             # Development roadmap
│   └── memory-bank.md                    # Memory bank system
├── development/                           # Development guides
│   ├── getting-started.md                # Setup and onboarding
│   ├── code-standards.md                 # Coding standards
│   ├── testing-strategy.md               # Testing approach
│   ├── build-system.md                   # Build system documentation
│   └── quality-assurance.md              # QA processes
├── components/                            # Component documentation
│   ├── cli-system.md                     # CLI implementation
│   ├── core-engine.md                    # Core analysis engine
│   ├── parsers.md                        # Parser implementations
│   ├── builders.md                       # Builder implementations
│   ├── validators.md                     # Validation system
│   └── constants-system.md               # Constants management
├── validation/                            # Validation framework docs
│   ├── overview.md                       # Validation framework overview
│   ├── real-world-validation.md          # Phase 2.5 framework
│   ├── agent-quality-testing.md          # Phase 2.6 framework
│   └── independent-framework-design.md   # Framework architecture
├── miri/                                  # MIRI Standard documentation
│   ├── specification.md                  # MIRI Standard spec
│   ├── schemas.md                        # Schema documentation
│   ├── compliance.md                     # Compliance guidelines
│   └── self-validation.md                # Self-compliance process
├── api/                                   # API reference documentation
│   ├── cli-commands.md                   # CLI command reference
│   ├── core-classes.md                   # Core class documentation
│   ├── parser-classes.md                 # Parser class documentation
│   └── builder-classes.md                # Builder class documentation
└── guides/                                # Development guides
    ├── contributing.md                    # Contribution guidelines
    ├── release-process.md                 # Release management
    ├── troubleshooting.md                 # Common issues and solutions
    └── performance.md                     # Performance optimization
```

## Memory Bank Structure (`memory-bank/`)

### Project Planning and Documentation System
```
memory-bank/
├── README.md                              # Memory bank overview
├── projectbrief.md                       # Core project definition
├── productContext.md                     # Product context and goals
├── systemPatterns.md                     # System architecture patterns
├── techContext.md                        # Technical context and decisions
├── activeContext.md                      # Current development focus
├── progress.md                           # Overall project progress
├── tasks/                                # Phase-specific task documentation
│   ├── task-template.md                  # Task documentation template
│   ├── phase-2-core-functionality.md    # Phase 2 tasks (COMPLETE)
│   ├── phase-2.5-real-world-validation.md # Phase 2.5 tasks (PLANNED)
│   ├── phase-2.6-agent-quality-comparison.md # Phase 2.6 tasks (PLANNED)
│   └── phase-3-ecosystem-integration.md # Phase 3 tasks (PLANNED)
└── archive/                              # Completed phase documentation
    └── phase-1-foundation.md             # Phase 1 archive
```

## Validation Frameworks Structure (`validation-frameworks/`)

### Independent Validation Systems (Phase 2.5+)
```
validation-frameworks/                     # 🆕 Independent validation systems
├── real-world-validation/                # Phase 2.5: Real-world validation
│   ├── .git/                            # Independent git repository
│   ├── services/                        # Target FastAPI services
│   │   ├── user-management-api/         # Simple user API
│   │   └── task-management-api/         # Simple task API
│   ├── sdk-generation/                  # SDK generation pipeline
│   │   ├── generators/                  # SDK generation tools
│   │   ├── templates/                   # SDK templates
│   │   └── outputs/                     # Generated SDKs
│   │       ├── standard-sdks/           # Normal generated SDKs
│   │       └── miri-enhanced-sdks/      # MIRI-enhanced SDKs
│   ├── testing/                         # Quality comparison testing
│   ├── docker-compose.yml               # Isolated environment
│   ├── Makefile                         # Independent build system
│   ├── requirements.txt                 # Framework dependencies
│   └── README.md                        # Standalone documentation
└── agent-code-quality/                  # Phase 2.6: AI agent benchmarking
    ├── .git/                            # Independent git repository
    ├── agents/                          # AI model integrations
    ├── benchmarks/                      # Test scenarios
    ├── test-packages/                   # Input SDKs for testing
    ├── analysis/                        # Quality analysis tools
    ├── results/                         # Benchmark results
    ├── dashboard/                       # Web interface
    ├── docker-compose.yml               # Isolated testing environment
    ├── Makefile                         # Independent build system
    ├── requirements.txt                 # Framework dependencies
    └── README.md                        # Standalone documentation
```

## Build System Structure (`make/`)

### Modular Makefile System
```
make/
├── build.mk                              # Build and packaging targets
├── clean.mk                             # Cleanup targets
├── docs.mk                              # Documentation targets (MkDocs)
├── install.mk                           # Installation and setup targets
├── lint.mk                              # Code quality and linting targets
├── setup.mk                             # Development environment setup
└── test.mk                              # Testing targets
```

## Scripts Structure (`scripts/`)

### Utility Scripts
```
scripts/
├── __init__.py
├── lint/                                # Linting and formatting scripts
├── qa/                                  # Quality assurance scripts
│   └── quality_dashboard.py            # Quality metrics dashboard
├── setup/                               # Setup and installation scripts
│   └── setup_dev_environment.sh        # Development environment setup
└── testing/                             # Testing utility scripts
```

## Key Design Principles

### 1. **Modular Organization**
- Clear separation of concerns between components
- Independent modules with well-defined interfaces
- Minimal coupling between components

### 2. **Scalable Architecture**
- Extensible plugin system for parsers and builders
- Configurable validation rules and schemas
- Support for multiple output formats and targets

### 3. **Developer Experience**
- Comprehensive documentation at all levels
- Clear naming conventions and structure
- Rich error messages and debugging support

### 4. **Testing Strategy**
- Unit tests for individual components
- Integration tests for end-to-end workflows
- Independent validation frameworks for real-world testing

### 5. **Future-Proof Design**
- Independent validation frameworks (can become separate repos)
- Extensible schema system for MIRI Standard evolution
- Modular build system for easy maintenance

## Navigation Tips

### For New Developers
1. Start with [Getting Started](../development/getting-started.md)
2. Review [Architecture](architecture.md)
3. Explore the `src/miri_py/` structure
4. Run tests to understand component interactions

### For Component Development
1. Understand the relevant component in `src/miri_py/`
2. Review existing tests in `tests/unit/`
3. Check constants in `src/miri_py/constants/`
4. Follow patterns from similar components

### For Integration Work
1. Review `tests/integration/` for end-to-end patterns
2. Understand the CLI system in `src/miri_py/cli/`
3. Check validation frameworks for real-world usage
4. Use memory bank documentation for context

This structure supports the project's evolution from Phase 2 (core functionality) through Phase 2.5 (real-world validation) and Phase 2.6 (AI agent benchmarking), with clear separation of concerns and independent validation systems.
