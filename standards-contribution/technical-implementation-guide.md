# MIRI Enhanced Packaging - Technical Implementation Guide

## Executive Summary

This document provides detailed technical implementation guidance for the MIRI Enhanced Packaging system, covering architecture, algorithms, performance characteristics, and integration patterns.

---

## 1. System Architecture

### 1.1 Core Components

```mermaid
graph TB
    subgraph "CLI Layer"
        A[miri generate] --> B[miri build] --> C[miri lint]
    end

    subgraph "Core Engine"
        D[MetadataGenerator] --> E[AST Parser]
        F[ValidationEngine] --> G[Rule Registry]
        H[WheelBuilder] --> I[PackageAnalyzer]
    end

    subgraph "External Integrations"
        J[twine check] --> K[pyroma]
        L[pydistcheck] --> M[check-wheel-contents]
    end

    A --> D
    C --> F
    C --> J
    B --> H
```

### 1.2 Data Flow Architecture

```mermaid
sequenceDiagram
    participant User
    participant CLI
    participant Generator
    participant AST Parser
    participant Validator
    participant Builder

    User->>CLI: miri generate
    CLI->>Generator: initialize
    Generator->>AST Parser: analyze source
    AST Parser-->>Generator: API surface
    Generator-->>CLI: metadata files

    User->>CLI: miri build
    CLI->>Builder: create wheel
    Builder->>Generator: ensure metadata
    Builder-->>CLI: enhanced wheel

    User->>CLI: miri lint wheel.whl
    CLI->>Validator: validate package
    Validator-->>CLI: compliance report
```

---

## 2. Metadata Generation Engine

### 2.1 AST Analysis Pipeline

#### Source Code Analysis
```python
class MiriASTParser:
    """Advanced AST parser for MIRI metadata extraction"""

    def analyze_module(self, module_path: Path) -> Dict[str, Any]:
        """Extract comprehensive API information"""
        tree = ast.parse(module_path.read_text())

        return {
            'classes': self._extract_classes(tree),
            'functions': self._extract_functions(tree),
            'constants': self._extract_constants(tree),
            'imports': self._extract_imports(tree),
            'complexity': self._calculate_complexity(tree)
        }

    def _extract_classes(self, tree: ast.AST) -> List[Dict]:
        """Extract class definitions with methods and properties"""
        classes = []
        for node in ast.walk(tree):
            if isinstance(node, ast.ClassDef):
                classes.append({
                    'name': node.name,
                    'docstring': ast.get_docstring(node),
                    'methods': self._extract_methods(node),
                    'properties': self._extract_properties(node),
                    'inheritance': [base.id for base in node.bases if isinstance(base, ast.Name)],
                    'decorators': [dec.id for dec in node.decorator_list if isinstance(dec, ast.Name)]
                })
        return classes
```

#### Type Annotation Processing
```python
def _extract_type_info(self, node: ast.AST) -> Dict[str, str]:
    """Extract type annotations and convert to string representations"""
    type_info = {}

    if hasattr(node, 'annotation') and node.annotation:
        type_info['type'] = ast.unparse(node.annotation)

    if hasattr(node, 'returns') and node.returns:
        type_info['return_type'] = ast.unparse(node.returns)

    return type_info
```

### 2.2 Pattern Extraction Algorithms

#### Usage Pattern Detection
```python
class PatternExtractor:
    """Extract common usage patterns from examples and tests"""

    def extract_patterns(self, source_dirs: List[Path]) -> List[Dict]:
        """Identify and extract reusable code patterns"""
        patterns = []

        for dir_path in source_dirs:
            for file_path in dir_path.rglob("*.py"):
                if self._is_example_file(file_path):
                    patterns.extend(self._analyze_example_file(file_path))

        return self._deduplicate_patterns(patterns)

    def _analyze_example_file(self, file_path: Path) -> List[Dict]:
        """Extract patterns from individual example files"""
        tree = ast.parse(file_path.read_text())
        patterns = []

        for node in ast.walk(tree):
            if isinstance(node, ast.FunctionDef):
                if self._is_usage_pattern(node):
                    patterns.append({
                        'name': self._generate_pattern_name(node),
                        'description': ast.get_docstring(node) or f"Usage pattern from {file_path.name}",
                        'code': ast.unparse(node),
                        'complexity': self._assess_complexity(node),
                        'tags': self._extract_tags(node)
                    })

        return patterns
```

### 2.3 Schema Generation

#### SDK Manifest Structure
```python
SDK_MANIFEST_SCHEMA = {
    "schema_version": "1.0",
    "package_info": {
        "name": str,
        "version": str,
        "description": str,
        "homepage": Optional[str],
        "repository": Optional[str]
    },
    "api_index": {
        "classes": List[ClassInfo],
        "functions": List[FunctionInfo],
        "constants": List[ConstantInfo],
        "modules": List[ModuleInfo]
    },
    "quick_reference": {
        "most_used": List[str],
        "entry_points": List[str],
        "common_patterns": List[str]
    },
    "error_handling": {
        "exceptions": List[ExceptionInfo],
        "error_codes": List[ErrorCodeInfo]
    }
}
```

---

## 3. Validation Engine Architecture

### 3.1 Rule-Based Validation System

#### Rule Registry Implementation
```python
class RuleRegistry:
    """Central registry for all validation rules"""

    def __init__(self):
        self.rules: Dict[str, ValidationRule] = {}
        self.profiles: Dict[str, ValidationProfile] = {}
        self._load_builtin_rules()

    def register_rule(self, rule: ValidationRule) -> None:
        """Register a new validation rule"""
        self.rules[rule.code] = rule

    def get_rules_for_profile(self, profile_name: str) -> List[ValidationRule]:
        """Get all rules for a specific validation profile"""
        profile = self.profiles.get(profile_name)
        if not profile:
            raise ValueError(f"Unknown profile: {profile_name}")

        return [self.rules[rule_code] for rule_code in profile.rules if rule_code in self.rules]

    def filter_rules(self,
                    categories: Optional[List[str]] = None,
                    severity: Optional[List[str]] = None,
                    tags: Optional[List[str]] = None,
                    applies_to: Optional[List[str]] = None) -> List[ValidationRule]:
        """Filter rules based on multiple criteria"""
        filtered_rules = list(self.rules.values())

        if categories:
            filtered_rules = [r for r in filtered_rules if r.category in categories]
        if severity:
            filtered_rules = [r for r in filtered_rules if r.severity in severity]
        if tags:
            filtered_rules = [r for r in filtered_rules if any(tag in r.tags for tag in tags)]
        if applies_to:
            filtered_rules = [r for r in filtered_rules if any(target in r.applies_to for target in applies_to)]

        return filtered_rules
```

#### Validator Implementation Pattern
```python
class BaseValidator:
    """Base class for all MIRI validators"""

    def __init__(self, config: Dict[str, Any] = None):
        self.config = config or {}

    def validate(self,
                package_path: Path,
                package_info: Dict[str, Any],
                config: Dict[str, Any] = None) -> List[ValidationIssue]:
        """Validate package against rule requirements"""
        raise NotImplementedError

    def _create_issue(self,
                     rule_code: str,
                     severity: str,
                     message: str,
                     file_path: Optional[str] = None,
                     context: Optional[Dict] = None) -> ValidationIssue:
        """Create a standardized validation issue"""
        return ValidationIssue(
            rule_code=rule_code,
            rule_name=self.config.get('rule_name', 'Unknown Rule'),
            category=self.config.get('category', 'general'),
            severity=severity,
            message=message,
            file_path=file_path,
            line_number=None,
            column_number=None,
            context=context or {}
        )
```

### 3.2 Multi-Tier Scoring Algorithm

#### Scoring Implementation
```python
class ScoringEngine:
    """Calculate compliance scores across multiple tiers"""

    TIER_WEIGHTS = {
        'standard_whl': 0.25,
        'miri_compliance': 0.35,
        'sdk_quality': 0.25,
        'best_practices': 0.15
    }

    def calculate_overall_score(self, tier_results: Dict[str, TierResult]) -> float:
        """Calculate weighted overall compliance score"""
        total_score = 0.0

        for tier_name, weight in self.TIER_WEIGHTS.items():
            tier_result = tier_results.get(tier_name)
            if tier_result:
                tier_score = self._calculate_tier_score(tier_result)
                total_score += tier_score * weight

        return min(100.0, max(0.0, total_score))

    def _calculate_tier_score(self, tier_result: TierResult) -> float:
        """Calculate score for individual tier"""
        if not tier_result.total_checks:
            return 0.0

        # Weight errors more heavily than warnings
        error_penalty = len(tier_result.errors) * 10
        warning_penalty = len(tier_result.warnings) * 3

        max_possible = tier_result.total_checks * 10
        actual_score = max_possible - error_penalty - warning_penalty

        return (actual_score / max_possible) * 100
```

---

## 4. Wheel Discovery Engine

### 4.1 Multi-Strategy Discovery

#### Discovery Strategy Pattern
```python
class WheelDiscoveryEngine:
    """Intelligent wheel discovery from multiple sources"""

    def __init__(self):
        self.strategies = [
            PipCacheStrategy(),
            DistInfoStrategy(),
            DownloadStrategy()
        ]

    def discover_wheel(self,
                      package_name: str,
                      package_version: Optional[str] = None,
                      download_if_missing: bool = False,
                      cache_dir: Optional[Path] = None) -> Optional[WheelDiscoveryResult]:
        """Attempt to discover wheel using multiple strategies"""

        for strategy in self.strategies:
            if not download_if_missing and isinstance(strategy, DownloadStrategy):
                continue

            result = strategy.find_wheel(package_name, package_version, cache_dir)
            if result and result.wheel_path and result.wheel_path.exists():
                return result

        return None
```

#### Pip Cache Strategy
```python
class PipCacheStrategy:
    """Find wheels in pip cache directory"""

    def find_wheel(self,
                  package_name: str,
                  package_version: Optional[str] = None,
                  cache_dir: Optional[Path] = None) -> Optional[WheelDiscoveryResult]:
        """Search pip cache for matching wheel"""

        cache_dirs = self._get_pip_cache_dirs()

        for cache_dir in cache_dirs:
            wheels_dir = cache_dir / "wheels"
            if not wheels_dir.exists():
                continue

            # Search for matching wheels
            pattern = f"{package_name.replace('-', '_')}-{package_version or '*'}-*.whl"
            matches = list(wheels_dir.rglob(pattern))

            if matches:
                # Return the most recent wheel
                latest_wheel = max(matches, key=lambda p: p.stat().st_mtime)
                return WheelDiscoveryResult(
                    wheel_path=latest_wheel,
                    source="pip_cache",
                    package_name=package_name,
                    package_version=self._extract_version(latest_wheel),
                    found_at=datetime.now(),
                    cleanup_needed=False
                )

        return None
```

### 4.2 Package Analysis Integration

#### Wheel Content Analysis
```python
class WheelAnalyzer:
    """Analyze wheel contents for MIRI compliance"""

    def analyze_wheel(self, wheel_path: Path) -> WheelAnalysisResult:
        """Comprehensive wheel analysis"""

        with zipfile.ZipFile(wheel_path, 'r') as wheel_zip:
            files = wheel_zip.namelist()

            analysis = WheelAnalysisResult(
                wheel_path=wheel_path,
                file_count=len(files),
                has_dist_info=self._has_dist_info(files),
                has_miri_metadata=self._has_miri_metadata(files),
                miri_files=self._find_miri_files(files),
                structure_issues=self._check_structure(files),
                metadata_quality=self._assess_metadata_quality(wheel_zip, files)
            )

        return analysis

    def _has_miri_metadata(self, files: List[str]) -> bool:
        """Check if wheel contains MIRI metadata"""
        return any('miri-metadata' in file_path for file_path in files)

    def _find_miri_files(self, files: List[str]) -> List[str]:
        """Find all MIRI metadata files in wheel"""
        return [f for f in files if 'miri-metadata' in f and f.endswith('.json')]
```

---

## 5. Build System Integration

### 5.1 Enhanced Build Process

#### MIRI Build Workflow
```python
class MiriBuildEngine:
    """Enhanced build system with MIRI metadata integration"""

    def build_enhanced_wheel(self,
                           project_path: Path,
                           output_dir: Path,
                           miri_suffix: bool = True,
                           validate_first: bool = False) -> BuildResult:
        """Build MIRI-enhanced wheel with validation"""

        build_steps = [
            self._ensure_metadata_exists,
            self._validate_if_requested,
            self._build_standard_wheel,
            self._create_miri_enhanced_wheel,
            self._validate_built_wheel
        ]

        context = BuildContext(
            project_path=project_path,
            output_dir=output_dir,
            miri_suffix=miri_suffix,
            validate_first=validate_first
        )

        for step in build_steps:
            try:
                step(context)
            except BuildError as e:
                return BuildResult(success=False, error=str(e))

        return BuildResult(
            success=True,
            standard_wheel=context.standard_wheel_path,
            miri_wheel=context.miri_wheel_path if miri_suffix else None,
            build_time=context.elapsed_time
        )
```

#### Wheel Naming Strategy
```python
def create_miri_wheel_name(original_wheel_path: Path) -> str:
    """Create MIRI-enhanced wheel name from original"""
    name_parts = original_wheel_path.stem.split('-')

    if len(name_parts) < 5:
        raise ValueError(f"Invalid wheel name format: {original_wheel_path.name}")

    package = name_parts[0]
    version = name_parts[1]
    python_tag = name_parts[2]
    abi_tag = name_parts[3]
    platform_tag = '-'.join(name_parts[4:])

    # Insert 'miri' before python tag
    miri_name = f"{package}-{version}-miri-{python_tag}-{abi_tag}-{platform_tag}.whl"
    return miri_name
```

---

## 6. Performance Optimization

### 6.1 Caching Strategies

#### Metadata Generation Caching
```python
class MetadataCache:
    """Intelligent caching for metadata generation"""

    def __init__(self, cache_dir: Path):
        self.cache_dir = cache_dir
        self.cache_dir.mkdir(parents=True, exist_ok=True)

    def get_cached_metadata(self,
                          source_files: List[Path],
                          cache_key: str) -> Optional[Dict[str, Any]]:
        """Retrieve cached metadata if source hasn't changed"""
        cache_file = self.cache_dir / f"{cache_key}.json"

        if not cache_file.exists():
            return None

        cache_mtime = cache_file.stat().st_mtime
        latest_source_mtime = max(f.stat().st_mtime for f in source_files if f.exists())

        if cache_mtime < latest_source_mtime:
            # Cache is stale
            return None

        try:
            return json.loads(cache_file.read_text())
        except (json.JSONDecodeError, IOError):
            return None

    def cache_metadata(self,
                      metadata: Dict[str, Any],
                      cache_key: str) -> None:
        """Cache generated metadata"""
        cache_file = self.cache_dir / f"{cache_key}.json"
        cache_file.write_text(json.dumps(metadata, indent=2, default=str))
```

### 6.2 Parallel Processing

#### Concurrent Validation
```python
import asyncio
from concurrent.futures import ThreadPoolExecutor

class ParallelValidator:
    """Run validation rules in parallel for better performance"""

    def __init__(self, max_workers: int = 4):
        self.max_workers = max_workers

    async def validate_parallel(self,
                              package_path: Path,
                              rules: List[ValidationRule]) -> List[ValidationIssue]:
        """Run validation rules concurrently"""

        with ThreadPoolExecutor(max_workers=self.max_workers) as executor:
            # Create tasks for each rule
            tasks = []
            for rule in rules:
                validator = self._get_validator(rule)
                task = asyncio.get_event_loop().run_in_executor(
                    executor,
                    validator.validate,
                    package_path,
                    {},
                    rule.config
                )
                tasks.append(task)

            # Wait for all validations to complete
            results = await asyncio.gather(*tasks, return_exceptions=True)

            # Collect all issues
            all_issues = []
            for result in results:
                if isinstance(result, Exception):
                    # Log error but continue
                    continue
                if isinstance(result, list):
                    all_issues.extend(result)

            return all_issues
```

---

## 7. Integration Patterns

### 7.1 CI/CD Integration

#### GitHub Actions Example
```yaml
name: MIRI Enhanced Packaging

on: [push, pull_request]

jobs:
  miri-validation:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v3
      - uses: actions/setup-python@v4
        with:
          python-version: '3.11'

      - name: Install MIRI tools
        run: pip install miri-py

      - name: Generate MIRI metadata
        run: miri generate --force

      - name: Validate MIRI compliance
        run: miri lint . --enhanced --format=json --output=miri-report.json

      - name: Build MIRI-enhanced package
        run: miri build --miri-suffix --validate-first

      - name: Upload MIRI artifacts
        uses: actions/upload-artifact@v3
        with:
          name: miri-enhanced-package
          path: |
            dist/*-miri-*.whl
            miri-report.json
```

### 7.2 PyPI Integration

#### Enhanced Package Metadata
```python
# Setup for PyPI publication
def prepare_pypi_metadata(miri_wheel_path: Path) -> Dict[str, Any]:
    """Prepare enhanced metadata for PyPI publication"""

    with zipfile.ZipFile(miri_wheel_path, 'r') as wheel_zip:
        # Extract MIRI metadata
        miri_files = [f for f in wheel_zip.namelist() if 'miri-metadata' in f]

        metadata = {}
        for file_path in miri_files:
            if file_path.endswith('sdk-manifest.json'):
                content = wheel_zip.read(file_path).decode('utf-8')
                manifest = json.loads(content)

                # Enhance PyPI metadata with MIRI information
                metadata.update({
                    'miri_enabled': True,
                    'miri_version': manifest.get('schema_version'),
                    'api_surface_documented': True,
                    'usage_patterns_available': len(manifest.get('usage_patterns', [])),
                    'agent_ready': True
                })

        return metadata
```

---

## 8. Error Handling and Recovery

### 8.1 Graceful Degradation

#### Validation Error Recovery
```python
class RobustValidator:
    """Validator with comprehensive error handling"""

    def validate_with_recovery(self,
                             package_path: Path,
                             rules: List[ValidationRule]) -> ValidationResult:
        """Validate with graceful error handling"""

        successful_validations = []
        failed_validations = []
        partial_results = []

        for rule in rules:
            try:
                validator = self._get_validator(rule)
                issues = validator.validate(package_path, {}, rule.config)
                successful_validations.append((rule, issues))

            except ValidationError as e:
                # Validation-specific error - record but continue
                failed_validations.append((rule, str(e)))

            except Exception as e:
                # Unexpected error - attempt partial validation
                try:
                    partial_issues = self._attempt_partial_validation(rule, package_path)
                    partial_results.append((rule, partial_issues, str(e)))
                except:
                    failed_validations.append((rule, f"Complete failure: {e}"))

        return ValidationResult(
            successful=successful_validations,
            failed=failed_validations,
            partial=partial_results,
            overall_success=len(failed_validations) < len(rules) * 0.5  # 50% success threshold
        )
```

---

## 9. Testing and Quality Assurance

### 9.1 Comprehensive Test Suite

#### Test Categories
```python
class MiriTestSuite:
    """Comprehensive test suite for MIRI functionality"""

    def run_all_tests(self) -> TestResults:
        """Run complete test suite"""

        test_categories = [
            self._test_metadata_generation,
            self._test_validation_engine,
            self._test_wheel_discovery,
            self._test_build_system,
            self._test_integration_scenarios,
            self._test_performance_benchmarks,
            self._test_error_recovery
        ]

        results = TestResults()

        for test_category in test_categories:
            try:
                category_results = test_category()
                results.add_category_results(category_results)
            except Exception as e:
                results.add_failure(f"Test category failed: {e}")

        return results
```

### 9.2 Performance Benchmarks

#### Benchmark Implementation
```python
class PerformanceBenchmarks:
    """Performance benchmarking for MIRI operations"""

    def benchmark_metadata_generation(self,
                                    package_sizes: List[str]) -> Dict[str, float]:
        """Benchmark metadata generation across package sizes"""

        results = {}

        for size in package_sizes:  # ['small', 'medium', 'large']
            test_package = self._create_test_package(size)

            start_time = time.time()
            generator = MetadataGenerator(test_package)
            generator.generate_all_metadata()
            end_time = time.time()

            results[size] = end_time - start_time

        return results

    def benchmark_validation_performance(self,
                                       rule_counts: List[int]) -> Dict[int, float]:
        """Benchmark validation performance with different rule counts"""

        results = {}
        test_package = self._create_test_package('medium')

        for rule_count in rule_counts:
            rules = self._get_test_rules(rule_count)

            start_time = time.time()
            validator = ParallelValidator()
            asyncio.run(validator.validate_parallel(test_package, rules))
            end_time = time.time()

            results[rule_count] = end_time - start_time

        return results
```

---

## 10. Future Enhancements

### 10.1 Machine Learning Integration

#### Pattern Learning
```python
class PatternLearningEngine:
    """Machine learning for pattern recognition and suggestion"""

    def learn_patterns(self,
                      package_corpus: List[Path]) -> PatternModel:
        """Learn common patterns from package corpus"""

        # Extract features from packages
        features = []
        labels = []

        for package_path in package_corpus:
            package_features = self._extract_features(package_path)
            package_patterns = self._extract_known_patterns(package_path)

            features.append(package_features)
            labels.append(package_patterns)

        # Train pattern recognition model
        model = self._train_pattern_model(features, labels)

        return PatternModel(model, self._create_feature_extractor())

    def suggest_improvements(self,
                           package_path: Path,
                           model: PatternModel) -> List[ImprovementSuggestion]:
        """Suggest improvements based on learned patterns"""

        package_features = model.feature_extractor.extract(package_path)
        predictions = model.predict_improvements(package_features)

        return [
            ImprovementSuggestion(
                category=pred.category,
                confidence=pred.confidence,
                description=pred.description,
                implementation_steps=pred.steps
            )
            for pred in predictions
            if pred.confidence > 0.7  # High confidence threshold
        ]
```

### 10.2 Real-time Validation

#### Live Feedback System
```python
class LiveValidationEngine:
    """Real-time validation feedback during development"""

    def __init__(self, project_path: Path):
        self.project_path = project_path
        self.file_watcher = FileWatcher(project_path)
        self.validation_cache = ValidationCache()

    async def start_live_validation(self) -> None:
        """Start monitoring project for changes"""

        async for file_change in self.file_watcher.watch():
            if file_change.is_relevant():
                # Re-validate affected components
                affected_rules = self._get_affected_rules(file_change)

                validation_task = asyncio.create_task(
                    self._validate_incrementally(affected_rules)
                )

                # Don't block on validation
                asyncio.ensure_future(
                    self._handle_validation_result(validation_task)
                )

    async def _validate_incrementally(self,
                                    rules: List[ValidationRule]) -> ValidationResult:
        """Perform incremental validation"""

        # Use cache for unchanged components
        cached_results = self.validation_cache.get_cached_results(rules)
        new_validations = [r for r in rules if r not in cached_results]

        if new_validations:
            new_results = await self._run_validations(new_validations)
            self.validation_cache.update(new_results)

        return ValidationResult.combine(cached_results, new_results)
```

---

This technical implementation guide provides the foundation for implementing and extending the MIRI Enhanced Packaging system. The modular architecture, comprehensive error handling, and performance optimization strategies ensure the system can scale to handle large codebases while providing fast, reliable validation and metadata generation.

For the latest implementation details and API reference, see the [miri-py repository](https://github.com/miri-standard/miri-py).
