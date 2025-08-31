# Phase 2.4: MIRI Linter Implementation

**Status**: 📋 PLANNED
**Priority**: HIGH
**Estimated Duration**: 2-3 weeks
**Dependencies**: Phase 2 (Core Functionality) ✅ COMPLETE

## Overview
Implement a comprehensive MIRI linter system that validates Python packages and SDKs for both standard WHL compliance and MIRI Standard compliance. This phase creates the essential validation tool that will be used extensively in Phase 2.5 for real-world validation and throughout the project lifecycle.

## Key Innovation: Multi-Layer Validation System

The MIRI linter provides the first comprehensive validation tool for:
1. **Standard WHL Compliance** - Integration with existing industry tools
2. **MIRI Standard Compliance** - Custom validation for MIRI metadata
3. **SDK Quality Assessment** - Comprehensive quality metrics
4. **Best Practices Validation** - Industry best practices enforcement

## Goals
- **Complete Linter Implementation**: Working `miri lint` command with all validation layers
- **Self-Validation Capability**: miri-py can validate itself and achieve high compliance
- **Rich Reporting System**: Beautiful, actionable validation reports
- **CI/CD Integration**: Ready for build pipeline integration
- **Foundation for Phase 2.5**: Tested linter ready for real-world validation

## Architecture Overview

### MIRI Linter System Structure
```
src/miri_py/
├── cli/
│   └── lint.py              # 🆕 miri lint command
├── linter/                  # 🆕 Complete linter system
│   ├── main.py              # Linter orchestrator
│   ├── validators/          # 4-layer validation system
│   ├── integrations/        # External tool integrations
│   ├── reporters/           # Rich reporting system
│   └── models/              # Linter data models
```

### Validation Flow
```mermaid
graph TD
    A[Python Package/WHL] --> B[MIRI Linter]

    B --> C[Layer 1: Standard WHL]
    B --> D[Layer 2: MIRI Compliance]
    B --> E[Layer 3: SDK Quality]
    B --> F[Layer 4: Best Practices]

    C --> G[Validation Results]
    D --> G
    E --> G
    F --> G

    G --> H[Rich Console Report]
    G --> I[JSON Report]
    G --> J[CI/CD Integration]
```

## Tasks

### 1. Core Linter Architecture 🎯 HIGH
**Priority**: HIGH - Foundation for all validation

#### 1.1 Project Structure Setup
- [ ] **Create Linter Module**: Set up `src/miri_py/linter/` directory structure
- [ ] **Core Models**: Define Pydantic models for validation results
- [ ] **Main Orchestrator**: Create `LinterMain` class to coordinate validation layers
- [ ] **CLI Integration**: Add `miri lint` command to existing CLI system
- [ ] **Configuration System**: Support for linter configuration and customization

#### 1.2 Data Models Implementation
- [ ] **ValidationResult Models**: Comprehensive result data structures
```python
class ValidationResult(BaseModel):
    """Base validation result model."""
    is_valid: bool
    score: float  # 0-100
    errors: List[str]
    warnings: List[str]
    suggestions: List[str]
    metadata: Dict[str, Any]

class ComplianceLevel(StrEnum):
    """MIRI compliance levels."""
    NONE = "none"           # 0-25%
    BASIC = "basic"         # 25-50%
    STANDARD = "standard"   # 50-75%
    ENHANCED = "enhanced"   # 75-90%
    EXEMPLARY = "exemplary" # 90-100%

class LinterReport(BaseModel):
    """Complete linter report."""
    package_info: PackageInfo
    overall_score: float
    compliance_level: ComplianceLevel
    standard_whl_result: StandardWHLResult
    miri_compliance_result: MIRIComplianceResult
    quality_assessment_result: QualityAssessmentResult
    best_practices_result: BestPracticesResult
    improvement_suggestions: List[str]
    validation_timestamp: datetime
```

#### 1.3 Main Linter Orchestrator
- [ ] **LinterMain Class**: Central coordination of all validation layers
- [ ] **Package Detection**: Automatically detect package type (source/wheel)
- [ ] **Validation Pipeline**: Orchestrate all validation layers
- [ ] **Result Aggregation**: Combine results from all validators
- [ ] **Error Handling**: Robust error handling and recovery

### 2. Layer 1: Standard WHL Validation 🎯 HIGH
**Priority**: HIGH - Integration with existing tools

#### 2.1 External Tool Integrations
- [ ] **check-wheel-contents Integration**: File structure and content validation
```python
class CheckWheelContentsValidator:
    """Integration with check-wheel-contents tool."""

    def validate(self, wheel_path: Path) -> CheckWheelResult:
        """Run check-wheel-contents validation."""
        result = subprocess.run([
            "check-wheel-contents", str(wheel_path)
        ], capture_output=True, text=True)

        return CheckWheelResult(
            passed=result.returncode == 0,
            issues=self._parse_issues(result.stdout),
            raw_output=result.stdout
        )
```

- [ ] **twine check Integration**: Metadata validation
- [ ] **pydistcheck Integration**: Distribution analysis
- [ ] **pyroma Integration**: Metadata quality scoring

#### 2.2 Standard Validation Orchestrator
- [ ] **StandardWHLValidator Class**: Coordinate all standard validations
- [ ] **Tool Detection**: Check for required tools and install if needed
- [ ] **Result Aggregation**: Combine results from all standard tools
- [ ] **Scoring System**: Calculate overall standard compliance score

#### 2.3 Package Structure Analysis
- [ ] **File Structure Validation**: Verify proper wheel structure
- [ ] **Metadata Completeness**: Check required metadata fields
- [ ] **Dependency Analysis**: Validate dependency specifications
- [ ] **Platform Compatibility**: Check platform tags and compatibility

### 3. Layer 2: MIRI Compliance Validation 🎯 HIGH
**Priority**: HIGH - Core MIRI functionality

#### 3.1 MIRI Metadata Detection and Validation
- [ ] **Metadata File Discovery**: Automatically find MIRI metadata files
```python
class MIRIMetadataDetector:
    """Detect and validate MIRI metadata files."""

    MIRI_FILES = {
        "sdk-manifest.json": "SDK manifest with API surface",
        "usage-patterns.json": "Usage patterns and examples",
        "migration-guide.json": "Version migration guide",
        "api-graph.json": "API dependency graph"
    }

    def detect_metadata(self, package_path: Path) -> MIRIMetadataInfo:
        """Detect MIRI metadata files in package."""
        found_files = {}
        for filename, description in self.MIRI_FILES.items():
            file_path = self._find_metadata_file(package_path, filename)
            if file_path:
                found_files[filename] = {
                    "path": file_path,
                    "description": description,
                    "size": file_path.stat().st_size
                }

        return MIRIMetadataInfo(
            found_files=found_files,
            missing_files=[f for f in self.MIRI_FILES if f not in found_files],
            completeness_score=len(found_files) / len(self.MIRI_FILES)
        )
```

- [ ] **Schema Validation**: Validate all MIRI files against JSON schemas
- [ ] **Cross-File Consistency**: Check consistency between MIRI files
- [ ] **Version Compatibility**: Validate MIRI schema versions

#### 3.2 Content Quality Assessment
- [ ] **API Surface Coverage Analysis**: Compare documented vs actual API
```python
class APICoverageAnalyzer:
    """Analyze API surface documentation coverage."""

    def analyze_coverage(self, package_path: Path, manifest: dict) -> APICoverageResult:
        """Calculate API documentation coverage."""
        # Extract actual API from source code
        actual_api = self.ast_parser.extract_api_surface(package_path)

        # Get documented API from manifest
        documented_api = manifest.get("api_surface", {})

        # Calculate coverage metrics
        total_endpoints = len(actual_api.get("functions", [])) + len(actual_api.get("classes", []))
        documented_endpoints = len(documented_api.get("functions", [])) + len(documented_api.get("classes", []))

        coverage_percentage = (documented_endpoints / total_endpoints) if total_endpoints > 0 else 0

        return APICoverageResult(
            total_endpoints=total_endpoints,
            documented_endpoints=documented_endpoints,
            coverage_percentage=coverage_percentage,
            missing_endpoints=self._find_missing_endpoints(actual_api, documented_api),
            quality_score=self._calculate_quality_score(documented_api)
        )
```

- [ ] **Example Quality Validation**: Test example code for correctness
- [ ] **Documentation Completeness**: Assess documentation quality
- [ ] **Usage Pattern Accuracy**: Validate usage patterns against actual API

#### 3.3 Compliance Scoring System
- [ ] **Compliance Percentage Calculation**: Weighted scoring across all areas
- [ ] **Compliance Level Determination**: Map percentage to compliance levels
- [ ] **Gap Analysis**: Identify specific areas for improvement
- [ ] **Improvement Prioritization**: Rank improvements by impact

### 4. Layer 3: SDK Quality Assessment 🎯 MEDIUM
**Priority**: MEDIUM - Comprehensive quality metrics

#### 4.1 Documentation Quality Analysis
- [ ] **Docstring Coverage**: Analyze docstring completeness and quality
- [ ] **README Assessment**: Evaluate README file quality
- [ ] **API Documentation**: Check API documentation completeness
- [ ] **Example Code Quality**: Validate example code in documentation

#### 4.2 Code Quality Integration
- [ ] **PEP 8 Compliance**: Integrate with flake8/black for style checking
- [ ] **Complexity Analysis**: Use radon for cyclomatic complexity
- [ ] **Type Annotation Coverage**: Check type hint completeness
- [ ] **Import Analysis**: Validate import structure and dependencies

#### 4.3 Test Coverage Analysis
- [ ] **Coverage Integration**: Integrate with coverage.py
- [ ] **Test Quality Assessment**: Analyze test structure and quality
- [ ] **Integration Test Detection**: Identify integration vs unit tests
- [ ] **Coverage Reporting**: Generate detailed coverage reports

### 5. Layer 4: Best Practices Validation 🎯 LOW
**Priority**: LOW - Industry best practices

#### 5.1 Security Assessment
- [ ] **Bandit Integration**: Security vulnerability scanning
- [ ] **Dependency Security**: Check for known vulnerabilities
- [ ] **File Permission Analysis**: Validate file permissions
- [ ] **Sensitive Data Detection**: Scan for hardcoded secrets

#### 5.2 Performance Indicators
- [ ] **Package Size Analysis**: Analyze wheel size and contents
- [ ] **Import Time Analysis**: Measure import performance
- [ ] **Dependency Weight**: Analyze dependency impact
- [ ] **Performance Recommendations**: Suggest optimizations

### 6. Rich Reporting System 🎯 HIGH
**Priority**: HIGH - User experience

#### 6.1 Console Reporter
- [ ] **Rich Console Output**: Beautiful terminal reports using Rich
```python
class ConsoleReporter:
    """Rich console reporting for linter results."""

    def generate_report(self, result: LinterReport) -> None:
        """Generate beautiful console report."""
        console = Console()

        # Header with package info
        console.print(f"\n[bold]MIRI-py Package Validation Report[/bold]")
        console.print("=" * 50)
        console.print(f"📦 Package: {result.package_info.name}")
        console.print(f"🕒 Validated: {result.validation_timestamp}")

        # Overall score with stars
        stars = "⭐" * (result.overall_score // 20)
        console.print(f"\n[bold]OVERALL SCORE: {result.overall_score}/100 {stars}[/bold]")

        # Validation layers with panels
        self._render_standard_whl_panel(result.standard_whl_result)
        self._render_miri_compliance_panel(result.miri_compliance_result)
        self._render_quality_assessment_panel(result.quality_assessment_result)
        self._render_improvement_suggestions(result.improvement_suggestions)
```

- [ ] **Progress Indicators**: Show validation progress
- [ ] **Color-Coded Results**: Use colors for pass/fail/warning
- [ ] **Detailed Breakdowns**: Expandable sections for details

#### 6.2 JSON Reporter
- [ ] **Structured JSON Output**: Machine-readable reports
- [ ] **Schema Definition**: Define JSON report schema
- [ ] **CI/CD Integration**: Format suitable for automation
- [ ] **Historical Tracking**: Support for trend analysis

#### 6.3 Report Customization
- [ ] **Output Format Selection**: Console, JSON, future HTML
- [ ] **Verbosity Levels**: Brief, standard, detailed reports
- [ ] **Focus Areas**: Report on specific validation layers
- [ ] **Threshold Configuration**: Custom pass/fail thresholds

### 7. CLI Integration 🎯 HIGH
**Priority**: HIGH - User interface

#### 7.1 Command Implementation
- [ ] **miri lint Command**: Add to existing CLI system
```python
@cli.command()
@click.argument('package_path', type=click.Path(exists=True))
@click.option('--detailed', is_flag=True, help='Show detailed validation results')
@click.option('--focus', multiple=True, help='Focus on specific validation areas')
@click.option('--format', type=click.Choice(['console', 'json']), default='console')
@click.option('--output', type=click.Path(), help='Output file for reports')
@click.option('--ci', is_flag=True, help='CI/CD mode with exit codes')
@click.option('--fail-under', type=int, help='Minimum score to pass')
@click.pass_context
def lint(ctx, package_path, detailed, focus, format, output, ci, fail_under):
    """Validate package compliance with MIRI Standard and best practices."""
    console = ctx.obj["CONSOLE"]

    try:
        linter = MIRILinter()
        result = linter.validate(Path(package_path))

        # Generate report
        if format == 'console':
            reporter = ConsoleReporter(detailed=detailed)
            reporter.generate_report(result)
        elif format == 'json':
            reporter = JSONReporter()
            report_data = reporter.generate_report(result)

            if output:
                with open(output, 'w') as f:
                    json.dump(report_data, f, indent=2)
            else:
                console.print_json(data=report_data)

        # CI/CD mode exit codes
        if ci:
            if fail_under and result.overall_score < fail_under:
                sys.exit(1)
            elif not result.is_valid:
                sys.exit(1)

    except Exception as e:
        console.print(f"[red]Error: {e}[/red]")
        sys.exit(1)
```

#### 7.2 Command Options and Flags
- [ ] **Validation Focus**: Select specific validation layers
- [ ] **Output Formats**: Console, JSON, future HTML
- [ ] **CI/CD Integration**: Exit codes and automation support
- [ ] **Configuration Files**: Support for linter configuration

#### 7.3 Help and Documentation
- [ ] **Comprehensive Help**: Detailed command help
- [ ] **Usage Examples**: Common usage patterns
- [ ] **Error Messages**: Clear, actionable error messages
- [ ] **Troubleshooting**: Common issues and solutions

### 8. Self-Validation Implementation 🎯 HIGH
**Priority**: HIGH - Eat our own dog food

#### 8.1 miri-py Self-Linting
- [ ] **Self-Validation Script**: Automated self-linting
- [ ] **Compliance Target**: Achieve EXEMPLARY compliance (90%+)
- [ ] **Gap Analysis**: Identify areas where miri-py needs improvement
- [ ] **Continuous Validation**: Add to CI/CD pipeline

#### 8.2 Self-Improvement Loop
- [ ] **Compliance Monitoring**: Track compliance over time
- [ ] **Automated Fixes**: Where possible, auto-fix compliance issues
- [ ] **Quality Metrics**: Track quality improvements
- [ ] **Documentation Updates**: Keep documentation in sync

## Independent Framework Makefile Targets

```makefile
# Add to existing make/test.mk

# Linter Testing
.PHONY: test-linter lint-self validate-self

test-linter: ## Test the MIRI linter functionality
	$(POETRY) run pytest tests/unit/linter/ -v
	$(POETRY) run pytest tests/integration/test_linter.py -v

lint-self: ## Run MIRI linter on miri-py itself
	$(POETRY) run python -m miri_py.cli.main lint . --detailed --format=json --output=self-validation.json

validate-self: lint-self ## Validate miri-py self-compliance
	@echo "Checking miri-py self-compliance..."
	@$(POETRY) run python scripts/check_self_compliance.py self-validation.json

# CI/CD Integration
.PHONY: lint-ci

lint-ci: ## Run linter in CI mode with thresholds
	$(POETRY) run python -m miri_py.cli.main lint . --ci --fail-under=85 --format=json
```

## Success Metrics

### Technical Metrics
- [ ] 100% successful validation of various package types
- [ ] Integration with all planned external tools
- [ ] <30 second validation time for typical packages
- [ ] 95%+ accuracy in compliance scoring

### Quality Metrics
- [ ] miri-py achieves EXEMPLARY compliance (90%+) with its own linter
- [ ] Clear, actionable improvement suggestions
- [ ] Comprehensive coverage of validation areas
- [ ] User-friendly reporting and visualization

### Integration Metrics
- [ ] Seamless CLI integration with existing commands
- [ ] CI/CD ready with proper exit codes
- [ ] JSON output suitable for automation
- [ ] Configuration system for customization

## Deliverables

### Core Linter System
- [ ] Complete `src/miri_py/linter/` implementation
- [ ] Working `miri lint` command with all validation layers
- [ ] Rich console and JSON reporting
- [ ] Integration with external validation tools

### Self-Validation System
- [ ] miri-py self-linting capability
- [ ] Automated compliance monitoring
- [ ] Self-improvement recommendations
- [ ] Continuous validation in CI/CD

### Documentation and Testing
- [ ] Comprehensive unit and integration tests
- [ ] CLI documentation and help system
- [ ] Usage examples and best practices
- [ ] Troubleshooting guides

### Foundation for Phase 2.5
- [ ] Tested linter ready for real-world validation
- [ ] Baseline quality metrics for comparison
- [ ] Validation methodology proven with self-testing
- [ ] Rich reporting system for quality analysis

## Phase Completion Criteria

### Functional Completeness
- [ ] All four validation layers implemented and tested
- [ ] Rich reporting system with console and JSON output
- [ ] CLI integration with comprehensive options
- [ ] Self-validation achieving high compliance scores

### Quality Assurance
- [ ] Comprehensive test coverage (90%+)
- [ ] Integration tests with real packages
- [ ] Performance benchmarks meeting targets
- [ ] Error handling and edge case coverage

### Documentation Readiness
- [ ] Complete API documentation
- [ ] User guides and examples
- [ ] Troubleshooting documentation
- [ ] Integration guides for CI/CD

### Phase 2.5 Preparation
- [ ] Linter validated with multiple package types
- [ ] Baseline metrics established
- [ ] Performance optimized for batch validation
- [ ] Ready for real-world validation scenarios

---

**Next Phase**: Phase 2.5 (Real-World Validation System) - Use the completed MIRI linter to validate real FastAPI services and generated SDKs, demonstrating quantifiable quality improvements from MIRI enhancement.
