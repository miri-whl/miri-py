# MIRI Linter Rule System

The MIRI Linter features a comprehensive, configurable rule system that enables precise validation of Python packages across different contexts and standards. You can now say **"run these rules for this validation"** and the system will execute exactly what you specify.

## 🎯 Core Features

### ✅ **1. Extensive Rule Library**
- **84+ Built-in Rules** covering PEP standards, file requirements, wheel structure, and MIRI compliance
- **JSON-Configured Rules** - Easy to add, modify, and maintain
- **Custom Validators** - Specialized validation logic for different rule types

### ✅ **2. Validation Profiles**
- **Pre-configured Rule Sets** for common validation scenarios
- **Flexible Filtering** by category, tags, severity, and package type
- **Custom Profile Creation** for specific validation requirements

### ✅ **3. Advanced Rule Filtering**
- **Package Type Targeting** - Rules that apply only to wheels, source, or installed packages
- **Category-based Grouping** - Organize rules by validation concern
- **Severity Filtering** - Focus on critical, error, warning, or info level issues
- **Tag-based Selection** - Use tags for cross-cutting concerns

### ✅ **4. MIRI-Specific Validation**
- **Agent Readiness Rules** - Ensure packages are AI agent-friendly
- **MIRI Metadata Validation** - sdk-manifest.json, usage-patterns.json, migration-guide.json
- **API Documentation Quality** - Comprehensive docstring validation

## 📁 Directory Structure

```
rules/
├── README.md                    # This overview document
├── README.applies-to.md         # Package type enumeration (wheel, source, installed, dist_info)
├── README.categories.md         # Rule category enumeration (14 categories)
├── README.severities.md         # Severity level enumeration (critical, error, warning, info)
├── README.tags.md              # Common tags for cross-cutting concerns
├── schemas/                     # JSON schemas for rule definitions
│   └── rule-set-v1.json        # Schema for rule set definitions
├── definitions/                 # Rule definition JSON files
│   ├── pep/                    # PEP-based validation rules (PEP 427, 566, 621, etc.)
│   │   ├── pep-427/           # Wheel format rules
│   │   ├── pep-566/           # Core metadata rules
│   │   ├── pep-621/           # pyproject.toml rules
│   │   └── ...                # Other PEP standards
│   ├── category/               # Rules organized by category
│   │   ├── files/             # Required files (README, LICENSE, CHANGELOG)
│   │   ├── wheel/             # NEW: Wheel structure validation (WHL-001 to WHL-004)
│   │   ├── security/          # Security vulnerability checks
│   │   └── structure/         # Package layout rules
│   ├── miri/                   # NEW: MIRI-specific rules
│   │   └── agent-readiness.json # Agent readiness rules (MIRI-001 to MIRI-004)
│   └── standards/              # Non-PEP standard rules
├── profiles/                   # NEW: Validation profiles for specific contexts
│   ├── basic-compliance.json           # Essential package compliance
│   ├── wheel-standard-compliance.json  # PEP 427 wheel compliance
│   ├── miri-full-compliance.json      # Complete MIRI Standard compliance
│   ├── wheel-content-validation.json  # Detailed wheel content validation
│   └── agent-readiness.json           # AI agent readiness validation
├── validators/                 # NEW: Custom validator implementations
│   ├── file_existence.py      # File presence validation
│   ├── wheel_structure.py     # NEW: Wheel ZIP and structure validation
│   ├── miri_metadata.py       # NEW: MIRI metadata file validation
│   └── api_documentation.py   # NEW: API docstring quality validation
├── executor.py                 # Rule execution engine with enhanced filtering
├── loader.py                   # Rule loading and parsing with schema validation
├── registry.py                 # Rule registry with advanced filtering
└── profile_loader.py          # NEW: Validation profile management
```

## 🔧 Rule System Architecture

### Rule Definition Format
```json
{
  "code": "WHL-001",
  "name": "Valid Wheel ZIP Structure",
  "category": "wheel",
  "severity": "critical",
  "applies_to": ["wheel"],
  "tags": ["structure", "format", "pep427"],
  "pep_reference": "PEP 427",
  "short_message": "Wheel file must be a valid ZIP archive",
  "long_message": "Detailed explanation...",
  "fix_message": "How to fix the issue...",
  "validator_class": "miri_py.linter.rules.validators.WheelStructureValidator",
  "validator_config": {
    "check_type": "zip_integrity"
  }
}
```

### Package Types (`applies_to`)
| Value | Constant | Description | Examples |
|-------|----------|-------------|----------|
| `wheel` | `APPLIES_TO_WHEEL` | Wheel distribution files | `package-1.0.0-py3-none-any.whl` |
| `source` | `APPLIES_TO_SOURCE` | Source distributions and project directories | `package-1.0.0.tar.gz`, project folders |
| `installed` | `APPLIES_TO_INSTALLED` | Installed packages in site-packages | `/site-packages/package/` |
| `dist_info` | `APPLIES_TO_DIST_INFO` | Package metadata directories | `/site-packages/package-1.0.0.dist-info/` |

### Rule Categories
| Category | Constant | Description | Example Rules |
|----------|----------|-------------|---------------|
| `metadata` | `CATEGORY_METADATA` | Package metadata validation | PEP 566 metadata fields |
| `wheel` | `CATEGORY_WHEEL` | Wheel structure and format | ZIP integrity, .dist-info presence |
| `files` | `CATEGORY_FILES` | Required and recommended files | README, LICENSE, CHANGELOG |
| `miri_metadata` | `CATEGORY_MIRI_METADATA` | MIRI standard files | sdk-manifest.json, usage-patterns.json |
| `miri_api` | `CATEGORY_MIRI_API` | API documentation quality | Docstring completeness, examples |
| `security` | `CATEGORY_SECURITY` | Security vulnerability checks | Known vulnerabilities, unsafe patterns |
| `quality` | `CATEGORY_QUALITY` | Code and package quality | Code style, best practices |
| `documentation` | `CATEGORY_DOCUMENTATION` | Documentation presence and quality | README quality, API docs |

### Severity Levels
| Level | Constant | Description | Usage |
|-------|----------|-------------|-------|
| `critical` | `SEVERITY_CRITICAL` | Must be fixed immediately | Corrupted files, invalid formats |
| `error` | `SEVERITY_ERROR` | Should be fixed | Missing required files, compliance violations |
| `warning` | `SEVERITY_WARNING` | Recommended to fix | Missing optional files, best practices |
| `info` | `SEVERITY_INFO` | Informational | Suggestions for improvement |

## 🎯 Validation Profiles

### Built-in Profiles

#### **basic-compliance**
Essential rules for any Python package:
- Required files (README, LICENSE)
- Basic wheel structure
- Core metadata validation
- **Target Score**: 80%

#### **wheel-standard-compliance**
Industry standard compliance for wheel files:
- PEP 427 wheel format validation
- File structure requirements
- Essential metadata validation
- **Target Score**: 85%
- **Applies To**: `wheel` packages only

#### **miri-full-compliance**
Complete MIRI Standard compliance for agent-ready packages:
- All basic and wheel compliance rules
- MIRI metadata files (sdk-manifest.json, usage-patterns.json)
- API documentation quality
- Agent readiness validation
- **Target Score**: 95%
- **Applies To**: `wheel`, `installed`, `source`

#### **agent-readiness**
AI agent discoverability and usage validation:
- MIRI metadata presence and quality
- API documentation completeness
- Usage pattern documentation
- **Applies To**: `wheel`, `installed`, `source`

## 💻 Usage Examples

### 1. Basic Rule Filtering
```python
from miri_py.linter.rules.registry import RuleRegistry
from miri_py.linter.rules.constants import APPLIES_TO_WHEEL, CATEGORY_FILES

registry = RuleRegistry()
registry.load_built_in_rules()

# Get all file-related rules for wheels
file_rules = registry.filter_rules(
    applies_to=[APPLIES_TO_WHEEL],
    categories=[CATEGORY_FILES],
    enabled_only=True
)
```

### 2. Using Validation Profiles
```python
from miri_py.linter.rules.profile_loader import ProfileLoader

profile_loader = ProfileLoader(registry)
profile_loader.load_built_in_profiles()

# Get rules for wheel standard compliance
rules = profile_loader.get_rules_for_profile(
    "wheel-standard-compliance",
    "wheel"
)

# Or filter by multiple criteria
custom_rules = profile_loader.filter_rules_by_criteria(
    package_type="wheel",
    categories=["files", "wheel"],
    severity_levels=["critical", "error"]
)
```

### 3. Creating Custom Profiles
```python
# Create a custom profile for critical issues only
custom_profile = profile_loader.create_custom_profile(
    name="critical-only",
    description="Only critical validation issues",
    package_type="wheel",
    categories=["wheel", "files"],
    # This would need to be implemented in the filtering
)
```

### 4. Advanced Rule Execution
```python
from miri_py.linter.rules.executor import RuleExecutor

executor = RuleExecutor(registry)

# Execute specific rules
violations = executor.execute_rules(
    rules=file_rules,
    package_path=Path("package.whl"),
    package_info={"name": "example", "version": "1.0.0"}
)
```

## 🆕 New Rule Categories

### Wheel Structure Rules (WHL-001 to WHL-004)
- **WHL-001**: Valid Wheel ZIP Structure - Ensures wheel is a valid ZIP archive
- **WHL-002**: Wheel Metadata Directory Present - Validates .dist-info directory presence
- **WHL-003**: Wheel Contains Python Code - Checks for Python code files
- **WHL-004**: Reasonable Wheel Size - Warns about excessively large wheels

### MIRI Agent Readiness Rules (MIRI-001 to MIRI-004)
- **MIRI-001**: MIRI Manifest Present - Validates sdk-manifest.json presence and structure
- **MIRI-002**: Usage Patterns Documented - Checks for usage-patterns.json
- **MIRI-003**: API Documentation Quality - Validates docstring completeness and examples
- **MIRI-004**: Migration Guide Available - Checks for migration-guide.json for major versions

## 🔧 Custom Validators

### WheelStructureValidator
Validates wheel file structure and integrity:
- ZIP file validity
- .dist-info directory presence
- Python code detection
- File size validation

### MiriMetadataValidator
Validates MIRI Standard metadata files:
- sdk-manifest.json structure and content
- usage-patterns.json presence and format
- migration-guide.json for major versions
- JSON schema validation

### ApiDocumentationValidator
Validates API documentation quality:
- Public function/class docstring presence
- Docstring length and completeness
- Usage example detection
- AST-based code analysis

## 🚀 CLI Integration

The rule system integrates with the MIRI CLI for flexible validation:

```bash
# Use validation profiles
miri-py lint --profile="wheel-standard-compliance" package.whl
miri-py lint --profile="miri-full-compliance" package/

# Filter by categories
miri-py lint --categories="wheel,files" package.whl

# Filter by severity
miri-py lint --severity="critical,error" package.whl

# Run specific rules
miri-py lint --rules="WHL-001,MIRI-001,FILE-001" package.whl

# Combine filters
miri-py lint --categories="wheel" --severity="error" --package-type="wheel" package.whl
```

## 📝 Adding New Rules

1. **Choose Rule Code**: Follow pattern `CATEGORY-NNN` (e.g., `WHL-005`, `MIRI-005`)
2. **Define in JSON**: Add to appropriate rule set file in `definitions/`
3. **Implement Validator**: Create or extend validator class in `validators/`
4. **Update Profiles**: Add to relevant validation profiles
5. **Test**: Ensure rule loads and executes correctly

### Example: Adding a New Rule
```json
{
  "code": "DOC-001",
  "name": "API Documentation Coverage",
  "category": "documentation",
  "severity": "warning",
  "applies_to": ["wheel", "source", "installed"],
  "tags": ["documentation", "api", "coverage"],
  "short_message": "Package should have comprehensive API documentation",
  "long_message": "All public APIs should be documented with examples and usage patterns",
  "validator_class": "miri_py.linter.rules.validators.ApiDocumentationValidator",
  "validator_config": {
    "check_type": "coverage",
    "min_coverage": 0.8
  }
}
```

## 🎉 Benefits of the New System

1. **Configurable Validation**: Run exactly the rules you need for your context
2. **Extensible Architecture**: Easy to add new rules and validators
3. **Profile-based Workflows**: Pre-configured validation for common scenarios
4. **Advanced Filtering**: Precise control over which rules to execute
5. **MIRI Standard Support**: Built-in validation for AI agent readiness
6. **Industry Standards**: Comprehensive PEP compliance validation
7. **Performance Optimized**: Only run relevant rules for each package type

**You can now create any validation scenario you need by combining rules, profiles, and filters!** 🚀
