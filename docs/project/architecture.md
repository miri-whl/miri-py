# Architecture

This document describes the high-level architecture and design principles of the miri-py system.

## System Overview

MIRI-py is designed as a **modular, extensible system** for analyzing Python codebases and generating MIRI Standard metadata. The architecture follows clean separation of concerns with well-defined interfaces between components.

```mermaid
graph TD
    A[CLI Interface] --> B[Core Engine]
    B --> C[Parsers]
    B --> D[Builders]
    B --> E[Validators]

    C --> C1[AST Parser]
    C --> C2[Docstring Parser]
    C --> C3[Example Extractor]

    D --> D1[Manifest Builder]
    D --> D2[Patterns Builder]
    D --> D3[Migration Builder]

    E --> E1[Schema Validator]
    E --> E2[Compliance Checker]

    F[Constants System] --> A
    F --> B
    F --> C
    F --> D
    F --> E

    G[Templates] --> D
    H[Schemas] --> E
```

## Core Components

### 1. CLI Interface (`miri_py.cli`)

**Purpose**: Provides a rich, user-friendly command-line interface using Click and Rich.

**Key Features**:
- Beautiful terminal output with colors and formatting
- Progress indicators and status reporting
- Comprehensive help and error messages
- Context-aware command suggestions

**Commands**:
- `miri init` - Initialize MIRI metadata in a project
- `miri validate` - Validate existing MIRI compliance
- `miri generate` - Generate MIRI metadata files

```python
# Example CLI architecture
@rich_click.group()
@click.pass_context
def cli(ctx: click.Context):
    """MIRI Standard Python implementation."""
    ctx.ensure_object(dict)
    ctx.obj["CONSOLE"] = Console()

@cli.command()
@click.pass_context
def validate(ctx: click.Context):
    """Validate MIRI compliance."""
    console = ctx.obj["CONSOLE"]
    # Rich formatting and progress indicators
```

### 2. Core Engine (`miri_py.core`)

**Purpose**: Orchestrates the analysis and generation process, coordinating between parsers, builders, and validators.

**Key Components**:
- **Analyzer**: Coordinates code analysis across multiple parsers
- **Generator**: Orchestrates metadata file generation
- **Validator**: Ensures MIRI compliance and schema validation
- **Models**: Pydantic data models for type safety and validation

```python
# Example core architecture
class MiriAnalyzer:
    def __init__(self):
        self.ast_parser = MiriASTParser()
        self.docstring_parser = DocstringParser()
        self.example_extractor = ExampleExtractor()

    def analyze_project(self, project_path: Path) -> AnalysisResult:
        # Coordinate analysis across parsers
        ast_data = self.ast_parser.analyze_directory(project_path)
        docstrings = self.docstring_parser.parse_directory(project_path)
        examples = self.example_extractor.extract_from_directory(project_path)

        return AnalysisResult(
            ast_data=ast_data,
            docstrings=docstrings,
            examples=examples
        )
```

### 3. Parsers (`miri_py.parsers`)

**Purpose**: Extract structured information from Python source code using various analysis techniques.

#### AST Parser (`ast_parser.py`)
- **Function**: Comprehensive Python source code analysis using Abstract Syntax Trees
- **Capabilities**:
  - API signature extraction
  - Class hierarchy analysis
  - Import dependency mapping
  - Code complexity metrics
  - Type annotation parsing

#### Docstring Parser (`docstring_parser.py`)
- **Function**: Multi-format docstring parsing and analysis
- **Supported Formats**: Google, NumPy, Sphinx, Epytext
- **Capabilities**:
  - Parameter and return type extraction
  - Example code identification
  - Documentation quality assessment

#### Example Extractor (`example_extractor.py`)
- **Function**: Discover and validate code examples from various sources
- **Sources**: Docstrings, test files, documentation, comments
- **Capabilities**:
  - Example code validation
  - Usage pattern identification
  - Integration test discovery

### 4. Builders (`miri_py.builders`)

**Purpose**: Generate MIRI Standard metadata files from analyzed code data.

#### Manifest Builder (`manifest_builder.py`)
- **Output**: `sdk-manifest.json`
- **Content**: API surface analysis, capabilities, dependencies

#### Patterns Builder (`patterns_builder.py`)
- **Output**: `usage-patterns.json`
- **Content**: Usage examples, integration patterns, best practices

#### Migration Builder (`migration_builder.py`)
- **Output**: `migration-guide.json`
- **Content**: Version compatibility, breaking changes, migration paths

### 5. Validators (`miri_py.core.validator`)

**Purpose**: Ensure generated metadata complies with MIRI Standard schemas and quality requirements.

**Validation Types**:
- **Schema Validation**: JSON schema compliance
- **Content Validation**: Semantic correctness
- **Quality Validation**: Completeness and usefulness metrics

### 6. Constants System (`miri_py.constants`)

**Purpose**: Centralized management of all constants, following industry best practices.

**Organization**:
- `cli.py` - CLI command and option constants
- `errors.py` - Error messages and status codes
- `files.py` - File paths, extensions, and patterns
- `metadata.py` - MIRI metadata field names
- `validation.py` - Validation rules and thresholds

## Data Flow Architecture

### Analysis Pipeline

```mermaid
sequenceDiagram
    participant CLI
    participant Core
    participant Parsers
    participant Builders
    participant Validators

    CLI->>Core: analyze_project(path)
    Core->>Parsers: parse_source_code()
    Parsers-->>Core: structured_data
    Core->>Builders: generate_metadata(data)
    Builders-->>Core: metadata_files
    Core->>Validators: validate_compliance(files)
    Validators-->>Core: validation_result
    Core-->>CLI: analysis_complete
```

### Generation Pipeline

```mermaid
graph LR
    A[Source Code] --> B[AST Analysis]
    A --> C[Docstring Parsing]
    A --> D[Example Extraction]

    B --> E[API Surface Data]
    C --> F[Documentation Data]
    D --> G[Usage Examples]

    E --> H[Manifest Builder]
    F --> I[Patterns Builder]
    G --> J[Migration Builder]

    H --> K[sdk-manifest.json]
    I --> L[usage-patterns.json]
    J --> M[migration-guide.json]

    K --> N[Schema Validation]
    L --> N
    M --> N

    N --> O[MIRI Compliant Package]
```

## Design Principles

### 1. **Modularity and Separation of Concerns**

Each component has a single, well-defined responsibility:
- **Parsers** only extract data
- **Builders** only generate metadata
- **Validators** only check compliance
- **CLI** only handles user interaction

### 2. **Type Safety and Data Validation**

All data structures use Pydantic models for:
- Runtime type validation
- Automatic serialization/deserialization
- Clear API contracts
- Rich error messages

```python
class AnalysisResult(BaseModel):
    """Analysis result with full type safety."""
    project_path: Path
    api_surface: Dict[str, Any]
    examples: List[ExampleMetadata]
    compliance_level: ComplianceLevel
    errors: List[str] = Field(default_factory=list)
```

### 3. **Extensibility and Plugin Architecture**

The system is designed for easy extension:
- **Parser Plugins**: Add new analysis capabilities
- **Builder Plugins**: Support new metadata formats
- **Validator Plugins**: Add custom compliance rules
- **Template System**: Customize output formats

### 4. **Error Handling and User Experience**

Comprehensive error handling with:
- **Structured Exceptions**: Domain-specific error types
- **Rich Error Messages**: Actionable feedback with suggestions
- **Graceful Degradation**: Continue processing when possible
- **Progress Reporting**: Real-time status updates

### 5. **Performance and Scalability**

Optimized for large codebases:
- **Incremental Analysis**: Only analyze changed files
- **Parallel Processing**: Multi-threaded parsing where safe
- **Memory Efficiency**: Stream processing for large files
- **Caching**: Avoid redundant analysis

## Integration Patterns

### 1. **Build System Integration**

```python
# Example: Poetry integration
[tool.poetry.scripts]
miri = "miri_py.cli.main:cli"

# Example: setuptools integration
[project.scripts]
miri = "miri_py.cli.main:cli"
```

### 2. **CI/CD Integration**

```yaml
# Example: GitHub Actions
- name: Validate MIRI Compliance
  run: |
    # miri-py is not on PyPI yet, and the repo is private during
    # incubation — this needs a token with access to miri-whl
    pip install git+https://${GH_TOKEN}@github.com/miri-whl/miri-py.git
    miri validate --strict
    miri generate --output ./miri-metadata/
```

### 3. **IDE Integration**

The architecture supports IDE integration through:
- **Language Server Protocol**: Real-time compliance checking
- **Rich Diagnostics**: Inline error reporting
- **Quick Fixes**: Automated compliance improvements

## Validation Framework Architecture

### Independent Framework Design

The validation frameworks (Phase 2.5 and 2.6) are designed as **completely independent systems**:

```mermaid
graph TD
    A[miri-py Core] --> B[Standard WHL]
    B --> C[Validation Framework]
    C --> D[MIRI-Enhanced WHL]

    C --> E[Real-World Testing]
    C --> F[AI Agent Benchmarking]

    E --> G[Quality Metrics]
    F --> H[Statistical Analysis]

    G --> I[Improvement Reports]
    H --> I
```

**Key Features**:
- **Self-Contained**: Each framework is a complete project
- **Independent Git Repos**: Can be extracted as separate repositories
- **Distribution**: installed as a package, not wired to a local checkout
  (from source while miri-py is unpublished; see [Install](../install.md))
- **Reproducible**: Docker environments for consistent testing

## Future Architecture Considerations

### 1. **Microservice Architecture**

For large-scale deployments:
- **Analysis Service**: Dedicated code analysis
- **Generation Service**: Metadata generation
- **Validation Service**: Compliance checking
- **API Gateway**: Unified interface

### 2. **Plugin Ecosystem**

Support for third-party extensions:
- **Parser Plugins**: Language-specific analyzers
- **Builder Plugins**: Custom metadata formats
- **Integration Plugins**: IDE and tool integrations

### 3. **Cloud Integration**

Cloud-native features:
- **Distributed Analysis**: Scale across multiple nodes
- **Metadata Registry**: Centralized metadata storage
- **Analytics Platform**: Usage and quality metrics

## Quality Assurance

### 1. **Testing Architecture**

```mermaid
graph TD
    A[Unit Tests] --> D[Quality Gate]
    B[Integration Tests] --> D
    C[Validation Framework Tests] --> D

    D --> E[Deployment]

    A --> A1[Component Isolation]
    A --> A2[Mock External Dependencies]

    B --> B1[End-to-End Workflows]
    B --> B2[CLI Integration]

    C --> C1[Real-World Validation]
    C --> C2[AI Agent Benchmarking]
```

### 2. **Code Quality Metrics**

- **Test Coverage**: Target 90%+ for core components
- **Type Coverage**: 100% type annotations
- **Documentation Coverage**: Comprehensive docstrings
- **Performance Benchmarks**: Analysis speed and memory usage

### 3. **Continuous Integration**

```yaml
# Quality pipeline
- Linting (ruff, black, mypy)
- Unit Tests (pytest)
- Integration Tests (full CLI)
- Documentation Build (mkdocs)
- Security Scan (bandit)
- Performance Tests (benchmarks)
```

This architecture provides a solid foundation for the MIRI Standard implementation while maintaining flexibility for future enhancements and integrations.
