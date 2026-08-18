---
name: oo-design
description: "Use when refactoring large/God classes, enforcing single responsibility, improving encapsulation, or designing class hierarchies in Python. Triggers: 'god class', 'SRP', 'refactor class', 'encapsulation', 'OO design'."
---


# OO Design Expert - Encapsulation, SRP & Refactoring Patterns

## Core Philosophy

**Every class should have one reason to change. Every method should do one thing. Every piece of data should live where it's used.**

God classes are the #1 source of complexity in any codebase. They're easy to create ("just add one more method") and expensive to fix. This expert helps you detect them early and break them apart systematically.

---

## Rule 1: God Class Detection

### What Is a God Class?

A god class is a class that:
- Has **too many responsibilities** (does too many things)
- Has **too many lines** (symptom of too many responsibilities)
- Has **too many dependencies** (talks to too many other objects)
- **Changes for many reasons** (violates SRP)

### Detection Heuristics

| Metric | Healthy | Warning | God Class |
|---|---|---|---|
| Lines of code | < 200 | 200-400 | > 400 |
| Methods | < 10 | 10-15 | > 15 |
| Constructor params | < 5 | 5-7 | > 7 |
| Responsibilities | 1 | 2 | 3+ |
| Import count | < 10 | 10-15 | > 15 |

### The "Describe It" Test

**Can you describe what the class does in ONE sentence without using "and"?**

```python
# ❌ GOD CLASS: "This class extracts metadata AND validates schemas AND runs
#   checks AND computes scores AND renders reports AND handles caching"
class WheelValidationOrchestrator:  # 740 lines, 5 responsibilities
    pass

# ✅ FOCUSED: "This class extracts agent-metadata files from a wheel"
class MetadataExtractor:  # ~200 lines, 1 responsibility
    pass
```

### God Class Symptoms Checklist

- [ ] Class has more than 400 lines
- [ ] Class has more than 15 methods
- [ ] Constructor has more than 7 parameters
- [ ] Class name includes "Manager", "Handler", "Processor", "Service" with vague scope
- [ ] Multiple unrelated groups of methods
- [ ] Methods that don't use most instance variables
- [ ] You can't describe it in one sentence without "and"
- [ ] Multiple developers frequently have merge conflicts in this file
- [ ] Tests require complex setup with many mocks

---

## Rule 2: Single Responsibility Principle (SRP)

### ❌ WRONG - Multiple Responsibilities

```python
# ❌ BAD: Class does extraction, schema validation, check execution, and scoring
class WheelValidationOrchestrator:
    def __init__(self, alert_registry, cache, config, console):
        self.alert_registry = alert_registry
        self.cache = cache
        self.config = config
        self.console = console

    # Responsibility 1: Metadata extraction
    def extract_metadata(self, wheel): ...
    def _find_agent_metadata_dir(self, wheel): ...
    def _read_dist_info(self, wheel): ...

    # Responsibility 2: Schema validation
    def validate_schemas(self, metadata): ...
    def _load_schema(self, name): ...
    def _collect_schema_errors(self, doc, schema): ...

    # Responsibility 3: Check execution
    def run_checks(self, wheel, metadata): ...
    def _resolve_conditional_checks(self, wheel): ...

    # Responsibility 4: Scoring
    def compute_scores(self, outcomes): ...
    def _apply_must_cap(self, score): ...

    # Responsibility 5: Reporting
    def render_report(self, result): ...
    def _format_violation_table(self, violations): ...
```

### ✅ RIGHT - One Responsibility Per Class

```python
# ✅ GOOD: Each class has ONE reason to change

class MetadataExtractor:
    """Extracts agent-metadata files from a wheel.

    Single responsibility: Locate and read metadata out of the archive.
    Changes when: The wheel layout convention changes.
    """

    def __init__(
        self,
        archive_reader: ArchiveReaderProtocol,
    ):
        self.archive_reader = archive_reader

    def extract(self, wheel: WheelArchive) -> MetadataBundle:
        """Read all agent-metadata files from the wheel."""
        ...


class SchemaValidator:
    """Validates metadata documents against their JSON Schemas.

    Single responsibility: Schema validation.
    Changes when: The schema set or validation strategy changes.
    """

    def __init__(
        self,
        schemas_dir: Path,
    ):
        self.schemas_dir = schemas_dir

    def validate(self, bundle: MetadataBundle) -> list[Violation]:
        """Validate every document, returning graded violations."""
        ...


class CheckRunner:
    """Runs all conformance checks against a wheel.

    Single responsibility: Orchestrate check execution.
    Changes when: Check execution strategy changes.
    """

    def __init__(self, checks: list[Check]):
        self.checks = checks

    def run_all(self, wheel: WheelArchive) -> list[CheckOutcome]:
        """Run all checks with isolation."""
        ...
```

---

## Rule 3: Tell, Don't Ask

### ❌ WRONG - Interrogating Objects

```python
# ❌ BAD: Pulling data out, making decisions externally
def run_check(check, wheel, runner_service):
    check_id = check.id
    if check.conditional and not wheel.has_binary_extensions:
        skip_reason = "condition_not_applicable"
        return CheckOutcome(skipped=True, reason=skip_reason)

    if check.needs_network and runner_service.offline:
        return CheckOutcome(skipped=True, reason="network_disabled")

    if check.needs_previous_release and wheel.previous_release is None:
        return CheckOutcome(skipped=True, reason="previous_release_unavailable")

    # External code knows too much about check applicability rules
    result = runner_service.execute(check_id)
    # ... more interrogation
```

### ✅ RIGHT - Objects Encapsulate Their Own Decisions

```python
from enum import Enum


class SkipReason(Enum):
    """Reasons a check may be skipped for a given wheel.

    Each reason knows its description and whether weight is forfeited.
    """
    CONDITION_NOT_APPLICABLE = ("condition_not_applicable", "Conditional check's trigger is absent; full weight scored")
    NETWORK_DISABLED = ("network_disabled", "Check needs the network; running offline")
    PREVIOUS_RELEASE_UNAVAILABLE = ("previous_release_unavailable", "Prior release could not be fetched; weight forfeited")

    def __init__(self, value: str, description: str):
        self._value_ = value
        self.description = description


class CheckContext(BaseModel):
    """A check paired with the wheel state it runs against."""

    conditional: bool = Field(default=False)
    needs_network: bool = Field(default=False)
    needs_previous_release: bool = Field(default=False)
    condition_applies: bool = Field(default=True)
    offline: bool = Field(default=False)
    previous_release_available: bool = Field(default=False)

    def get_skip_reason(self) -> SkipReason | None:
        """Determine if this check should be skipped.

        Encapsulates ALL applicability logic in one place.
        External code asks "should I skip?" not "is the wheel pure-Python?"
        """
        if self.conditional and not self.condition_applies:
            return SkipReason.CONDITION_NOT_APPLICABLE
        if self.needs_network and self.offline:
            return SkipReason.NETWORK_DISABLED
        if self.needs_previous_release and not self.previous_release_available:
            return SkipReason.PREVIOUS_RELEASE_UNAVAILABLE
        return None

    def should_run(self) -> bool:
        """Check if this check should execute."""
        return self.get_skip_reason() is None


# ✅ GOOD: Ask the object, don't interrogate it
def run_check(ctx: CheckContext) -> CheckOutcome:
    skip_reason = ctx.get_skip_reason()
    if skip_reason is not None:
        return CheckOutcome(skipped=True, reason=skip_reason)
    # Continue executing...
```

---

## Rule 4: Law of Demeter ("Don't Talk to Strangers")

### ❌ WRONG - Reaching Through Objects

```python
# ❌ BAD: Reaching through multiple levels
wheel.dist_info.metadata.version
self.config.alert_registry.alerts.get(check_id)
self.linter.pipeline.layer_manager.get_layer()

# ❌ BAD: Exposing internal structure
class VersionCoherenceCheck:
    def get_declared_version(self, wheel):
        return wheel.dist_info.metadata.version  # 3 levels deep!
```

### ✅ RIGHT - Ask Your Direct Collaborators Only

```python
# ✅ GOOD: Each object provides what's needed
class WheelArchive(BaseModel):
    declared_name: str = Field(default="")
    declared_version: str = Field(default="")

    @computed_field
    @property
    def has_declared_identity(self) -> bool:
        """Check if METADATA declared a name and version."""
        return bool(self.declared_name) and bool(self.declared_version)

# ✅ GOOD: Ask direct collaborator only
class VersionCoherenceCheck:
    def run(self, wheel: WheelArchive) -> list[Violation]:
        if wheel.has_declared_identity:
            # Work with direct attributes, not reaching through
            return self._compare_versions(
                wheel.declared_name,
                wheel.declared_version,
            )
        return []
```

**Law of Demeter Rules:**
- A method can call methods on `self`
- A method can call methods on its parameters
- A method can call methods on objects it creates
- A method should NOT call methods on objects returned by other methods (no "train wreck" chains)

---

## Rule 5: Feature Envy Detection

### What Is Feature Envy?

A method that uses more features (data/methods) from another class than from its own class.

### ❌ WRONG - Feature Envy

```python
# ❌ BAD: This method uses the score result's data more than its own
class ReportRenderer:
    def calculate_score_summary(self, result: ScoreResult):
        # Uses 5 attributes from result, 0 from self
        conformance = result.conformance
        must_failed = result.must_check_failed
        health = result.health
        violations = result.violations
        skipped = result.skipped_checks

        band = "gold" if conformance >= 90 else "silver" if conformance >= 75 else "bronze"
        status = "non-conforming" if must_failed else "conforming"
        return {"band": band, "status": status, "violations": len(violations)}
```

### ✅ RIGHT - Move Logic to Where Data Lives

```python
# ✅ GOOD: Grade-band logic lives on the score model
class ScoreResult(BaseModel):
    conformance: float = Field(default=0.0)
    health: float = Field(default=0.0)
    must_check_failed: bool = Field(default=False)
    violations: list[Violation] = Field(default_factory=list)

    @computed_field
    @property
    def grade_band(self) -> str:
        """Grade band assessment - lives where the data is."""
        if self.conformance >= GOLD_THRESHOLD:
            return GradeBand.GOLD.value
        if self.conformance >= SILVER_THRESHOLD:
            return GradeBand.SILVER.value
        if self.conformance >= BRONZE_THRESHOLD:
            return GradeBand.BRONZE.value
        return GradeBand.NON_CONFORMING.value

    @computed_field
    @property
    def is_conforming(self) -> bool:
        """Conformance status - lives where the data is."""
        return not self.must_check_failed

    @computed_field
    @property
    def violation_count(self) -> int:
        """Total graded violations."""
        return len(self.violations)


# ✅ GOOD: ReportRenderer uses the score result's own properties
class ReportRenderer:
    def render_summary(self, result: ScoreResult):
        self.console.print_band(result.grade_band)
        self.console.print_status(result.is_conforming)
        self.console.print_count(result.violation_count)
```

---

## Rule 6: Composition Over Inheritance

### ❌ WRONG - Deep Inheritance for Code Reuse

```python
# ❌ BAD: Inheritance used for code reuse, not IS-A
class BaseValidator:
    def extract(self): ...
    def log(self): ...
    def cache(self): ...

class WheelValidator(BaseValidator):
    def validate_wheel(self): ...

class ProjectValidator(BaseValidator):
    def validate_project(self): ...

# Problem: Both inherit extract/log/cache even if they
# need different implementations. Fragile base class problem.
```

### ✅ RIGHT - Composition for Code Reuse

```python
# ✅ GOOD: Compose behavior from focused components
class LintPipeline:
    """Lints a wheel using composed collaborators."""

    def __init__(
        self,
        extractor: MetadataExtractor,   # Composition
        schema_validator: SchemaValidator, # Composition
        check_runner: CheckRunner,       # Composition
        scorer: TwoScoreEngine,          # Composition
    ):
        self.extractor = extractor
        self.schema_validator = schema_validator
        self.check_runner = check_runner
        self.scorer = scorer

    def lint(self, wheel_path: Path) -> LintResult:
        """Lint a wheel through composed stages."""
        bundle = self.extractor.extract(wheel_path)
        violations = self.schema_validator.validate(bundle)
        outcomes = self.check_runner.run_all(bundle)
        scores = self.scorer.score(outcomes, violations)
        return LintResult(scores=scores, outcomes=outcomes)
```

**When to use inheritance (IS-A):**
- True type hierarchies (Dog IS-A Animal)
- Abstract base classes defining contracts (Protocol/ABC)
- Enum hierarchies

**When to use composition (HAS-A):**
- Code reuse (extracting shared behavior)
- Combining capabilities
- When components need independent testing
- When components have different lifecycles

---

## Rule 7: Extract Class Refactoring Pattern

### Step-by-Step God Class Extraction

When you identify a god class, follow this systematic extraction:

#### Step 1: Identify Responsibility Groups

```python
# Group methods by what they operate on
class GodClass:
    # GROUP A: Extraction methods (all touch the archive)
    def open_wheel(self): ...
    def read_metadata_files(self): ...
    def read_dist_info(self): ...

    # GROUP B: Schema methods (all touch schema state)
    def load_schema(self): ...
    def validate_document(self): ...
    def collect_schema_errors(self): ...

    # GROUP C: Scoring methods (all touch score state)
    def compute_conformance(self): ...
    def compute_health(self): ...
```

#### Step 2: Create New Classes for Each Group

```python
class MetadataExtractor:
    """Extracted from GodClass - archive responsibility."""
    def open(self): ...
    def read_metadata(self): ...
    def read_dist_info(self): ...

class SchemaValidator:
    """Extracted from GodClass - schema responsibility."""
    def load(self): ...
    def validate(self): ...
    def collect_errors(self): ...

class TwoScoreEngine:
    """Extracted from GodClass - scoring responsibility."""
    def conformance(self): ...
    def health(self): ...
```

#### Step 3: Delegate from Original (Temporary)

```python
class GodClass:
    """Temporary: delegates to extracted classes for backward compatibility."""

    def __init__(self, ...):
        self._extractor = MetadataExtractor(...)
        self._schema_validator = SchemaValidator(...)
        self._scorer = TwoScoreEngine(...)

    # Deprecated delegating methods
    def read_metadata_files(self):
        warnings.warn("Use MetadataExtractor directly", DeprecationWarning)
        return self._extractor.read_metadata()
```

#### Step 4: Update Callers to Use New Classes Directly

#### Step 5: Remove Delegating Methods and Original Class

---

## Rule 8: No Module-Level Mutable State

### ❌ WRONG - Module-Level Globals

```python
# ❌ BAD: Module-level mutable state
_cache = {}
_instance = None
_counter = 0

def process(data):
    global _counter
    _counter += 1
    _cache[data.id] = data
```

**Problems:**
- Untestable (state persists between tests)
- Thread-unsafe
- Hidden dependencies
- Makes class instantiation order matter

### ✅ RIGHT - Instance State via Dependency Injection

```python
# ✅ GOOD: State lives on instances, injected via constructor
class WheelScanner:
    def __init__(self, cache: WheelCache, metrics: Metrics):
        self._cache = cache
        self._metrics = metrics

    def scan(self, wheel: WheelArchive) -> None:
        self._metrics.increment()
        self._cache.put(wheel.filename, wheel)
```

---

## Rule 9: No Service Locator Pattern

### ❌ WRONG - Service Locator

```python
# ❌ BAD: Hidden dependencies, untestable
class LintPipeline:
    def lint(self, wheel_path):
        # Who provides these? When? What order?
        registry = ServiceFactory.get_instance("alert_registry")
        cache = ServiceFactory.get_instance("cache")
        console = ServiceFactory.get_instance("console")
        # ... hidden dependency graph
```

### ✅ RIGHT - Composition Root

```python
# ✅ GOOD: All wiring happens at startup, in one place
class LinterCompositionRoot:
    """Wires all dependencies at CLI startup.

    This is the ONLY place where concrete classes are instantiated.
    All business logic depends on abstractions (Protocol/ABC).
    """

    def __init__(self, config: LinterConfig):
        # Infrastructure
        self._schema_validator = SchemaValidator(config.schemas_dir)
        self._alert_registry = AlertRegistry(config.alerts_dir)

        # Extraction + validation
        self._extractor = MetadataExtractor(
            archive_reader=self._archive_reader,
        )

        # Checks
        self._checks = [
            WheelStructureCheck(),
            VersionCoherenceCheck(),
            ExamplesRunnableCheck(),
        ]
        self._check_runner = CheckRunner(self._checks)

        # Pipeline
        self.pipeline = LintPipeline(
            extractor=self._extractor,
            schema_validator=self._schema_validator,
            check_runner=self._check_runner,
            scorer=TwoScoreEngine(self._alert_registry),
        )
```

---

## Refactoring Decision Tree

```
Is the class > 400 lines?
├── YES → Identify responsibility groups → Extract Class
└── NO → Continue

Does the class have > 7 constructor params?
├── YES → Some params form a group → Extract Parameter Object
└── NO → Continue

Does a method use more of another object's data?
├── YES → Feature Envy → Move Method to that object
└── NO → Continue

Does the method chain through 3+ objects?
├── YES → Law of Demeter violation → Add delegation method
└── NO → Continue

Can you describe the class without "and"?
├── NO → Multiple responsibilities → Extract Class
└── YES → Class is focused ✅
```

---

## Anti-Patterns Summary

| Anti-Pattern | Symptom | Refactoring |
|---|---|---|
| God Class | > 400 lines, multiple responsibilities | Extract Class |
| Feature Envy | Method uses other object's data | Move Method |
| Shotgun Surgery | One change touches many classes | Move related code together |
| Service Locator | `ServiceFactory.get_instance()` | Dependency Injection |
| Module-Level State | `global _counter` | Instance state via DI |
| Deep Inheritance | 4+ levels, fragile base class | Composition |
| Data Class (no behavior) | Class with only getters | Add methods (Tell Don't Ask) |
| Train Wreck | `a.b.c.d.method()` | Law of Demeter - delegate |
| Primitive Obsession | Raw strings for statuses | Enums with behavior |

---

## Checklist

Before creating or modifying a class:

- [ ] Can describe class purpose in one sentence without "and"
- [ ] Class has < 400 lines (ideally < 200)
- [ ] Class has < 15 methods (ideally < 10)
- [ ] Constructor has < 7 parameters (ideally < 5)
- [ ] No module-level mutable state
- [ ] No Service Locator pattern (ServiceFactory.get_instance())
- [ ] No "train wreck" method chains (a.b.c.d)
- [ ] Methods use `self` data more than parameter data (no feature envy)
- [ ] Calculations live where the data is (Tell, Don't Ask)
- [ ] Composition preferred over inheritance for code reuse
- [ ] Dependencies injected via constructor, not created internally

---

## Integration with Other Experts

- **Pydantic Expert**: Encapsulate calculations in model methods (Rule 4, Rule 8)
- **Enum Expert**: Replace primitive obsession with enums (SkipReason, Severity, GradeBand)
- **Error Handling Expert**: Exception hierarchy follows SRP
- **Architecture Expert**: Composition Root replaces Service Locator
- **Singledispatch Expert**: Eliminates isinstance chains in god methods
- **DI Standard**: Constructor injection, depend on abstractions

---

**Remember**: The best time to break a god class is before it becomes one. Watch for the symptoms, apply the "describe it" test, and extract early. Every 100-line class you extract saves 10 hours of future debugging.
