# System Patterns: MIRI-py Architecture

## Overall Architecture

### Modular Design Philosophy
MIRI-py follows a clean, modular architecture that separates concerns and enables extensibility:

```
src/miri_py/
├── cli/           # Command-line interface layer
├── core/          # Core business logic
├── parsers/       # Code analysis and extraction  
├── builders/      # Metadata generation
└── __init__.py    # Package exports
```

### Key Architectural Decisions

#### 1. CLI-First Design
- **Pattern**: Rich + Click for beautiful command-line experience
- **Rationale**: Primary user interaction is through CLI, must be delightful
- **Implementation**: `rich-click` for enhanced help, `rich.console` for output formatting

#### 2. Separation of Concerns
- **CLI Layer**: User interaction, argument parsing, output formatting
- **Core Layer**: Business logic, validation rules, orchestration
- **Parser Layer**: Code analysis, AST traversal, metadata extraction
- **Builder Layer**: Structured metadata generation and serialization

#### 3. Plugin Architecture (Future)
- **Pattern**: Extensible validation and generation plugins
- **Rationale**: Different projects may need custom validation rules
- **Design**: Interface-based plugin system with discovery mechanism

## Core Components

### CLI Module (`cli/`)
**Pattern**: Command registration with shared context

```python
# main.py - Central command dispatcher
@rich_click.group()
def cli(ctx, verbose, quiet):
    """Main CLI entry point with shared configuration"""
    
# Subcommands register themselves
cli.add_command(init_command, name="init")
cli.add_command(validate_command, name="validate")
```

**Key Patterns**:
- Shared context object for configuration
- Rich formatting for all output
- Consistent error handling and user feedback
- Progress indicators for long-running operations

### Core Module (`core/`)
**Pattern**: Service layer with clear responsibilities

#### Validator (`validator.py`)
```python
class MiriValidator:
    def quick_check(self, path: Path) -> ValidationResult
    def validate_project(self, path: Path) -> DetailedValidationResult
    def _has_miri_config(self, path: Path) -> bool
    def _find_package_directory(self, path: Path) -> Optional[Path]
```

**Patterns**:
- Result objects for structured return values
- Private methods for internal logic
- Path-based operations with proper error handling
- Extensible validation rule system

#### Generator (`generator.py`)
**Pattern**: Builder pattern for metadata creation
- Orchestrates parsers and builders
- Handles different metadata file types
- Manages output formatting and validation

### Parser Module (`parsers/`)
**Pattern**: Specialized parsers for different code aspects

#### AST Parser (`ast_parser.py`)
- **Purpose**: Extract structural information from Python code
- **Pattern**: Visitor pattern for AST traversal
- **Output**: Function signatures, class hierarchies, import dependencies

#### Docstring Parser (`docstring_parser.py`)  
- **Purpose**: Extract and structure documentation
- **Pattern**: Parser combinators for different docstring formats
- **Output**: Structured documentation with examples and parameters

#### Example Extractor (`example_extractor.py`)
- **Purpose**: Find and validate code examples
- **Pattern**: Pattern matching with execution validation
- **Output**: Verified, runnable code examples

### Builder Module (`builders/`)
**Pattern**: Specialized builders for each metadata type

#### Manifest Builder (`manifest_builder.py`)
- **Purpose**: Generate `sdk-manifest.json`
- **Input**: AST analysis, package metadata
- **Output**: Structured SDK capabilities and API surface

#### Patterns Builder (`patterns_builder.py`)
- **Purpose**: Generate `usage-patterns.json`
- **Input**: Examples, docstrings, test cases
- **Output**: Common usage scenarios and code patterns

## Design Patterns in Use

### 1. Result Pattern
**Usage**: All validation and generation operations
```python
@dataclass
class ValidationResult:
    is_compliant: bool
    compliance_level: str
    errors: List[str]
    warnings: List[str]
    suggestions: List[str]
```

**Benefits**:
- Explicit error handling
- Rich feedback for users
- Composable operations
- Type safety

### 2. Builder Pattern
**Usage**: Metadata generation
```python
class ManifestBuilder:
    def __init__(self):
        self._manifest = {}
    
    def add_capabilities(self, capabilities: List[str]) -> 'ManifestBuilder'
    def add_api_surface(self, api: Dict) -> 'ManifestBuilder'  
    def build(self) -> Dict
```

**Benefits**:
- Flexible metadata construction
- Validation at build time
- Immutable final results
- Chainable operations

### 3. Strategy Pattern
**Usage**: Different validation strategies
```python
class ValidationStrategy(Protocol):
    def validate(self, project: ProjectInfo) -> ValidationResult

class BasicValidation(ValidationStrategy): ...
class StrictValidation(ValidationStrategy): ...
class CustomValidation(ValidationStrategy): ...
```

### 4. Template Method Pattern
**Usage**: CLI command structure
```python
class BaseCommand:
    def execute(self, ctx: Context) -> None:
        self.validate_input(ctx)
        result = self.perform_operation(ctx)
        self.format_output(result, ctx)
    
    def perform_operation(self, ctx: Context) -> Any:
        raise NotImplementedError
```

## Component Relationships

### Data Flow
```
CLI Input → Core Validator → Parsers → Analysis Results
                ↓
CLI Output ← Builders ← Metadata Generation ← Analysis Results
```

### Dependency Graph
- **CLI** depends on **Core** (business logic)
- **Core** depends on **Parsers** and **Builders** 
- **Parsers** are independent (can be used separately)
- **Builders** depend on **Parser** output formats

### Error Handling Strategy
1. **Input Validation**: CLI layer validates user input
2. **Business Logic Errors**: Core layer returns Result objects
3. **System Errors**: Propagated with context to CLI layer
4. **User Feedback**: CLI layer formats all errors with Rich

## Testing Architecture

### Test Organization
```
tests/
├── unit/          # Fast, isolated tests
│   ├── test_validator.py
│   └── test_*.py
└── integration/   # End-to-end CLI tests
    └── test_cli.py
```

### Testing Patterns
- **Unit Tests**: Mock external dependencies, focus on logic
- **Integration Tests**: Use Click's test runner for CLI testing
- **Fixtures**: Shared test data and project structures
- **Mocking**: Filesystem operations and external calls

---
*These patterns ensure maintainable, extensible, and testable code that can evolve with the MIRI Standard.*
