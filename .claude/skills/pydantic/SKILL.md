---
name: pydantic
description: "Use when working with Pydantic V2 models — @field_validator, model_config, validation, serialization, encapsulation patterns. Triggers: 'pydantic', 'BaseModel', 'field_validator', 'model_config'."
---


# Pydantic Expert - Project-Specific Patterns

**Core Philosophy**: Pydantic provides compile-time guarantees. Trust them. Don't write defensive code.

## Project Reference Files

- @src/miri_py/linter/models/ — result and violation models
- @src/miri_py/constants/ — sentinel values and constants

---

## Project Rules Summary

### Rule 1: Trust Pydantic Type Guarantees
- ❌ No `if user.name is not None:` checks on guaranteed fields
- ❌ No `getattr(user, "age", 0)` on Pydantic models
- ❌ No `hasattr(user, "name")` on typed classes
- ✅ Direct access: `print(user.name)`, `age = user.age`

### Rule 2: Use Sentinel Values, Never `| None`
```python
# ❌ BAD
host: str | None = Field(default=None)

# ✅ GOOD
DEFAULT_HOST_UNKNOWN: Final[str] = "unknown"
host: str = Field(default=DEFAULT_HOST_UNKNOWN)
```

### Rule 3: Validators Only for Business Logic
- Pydantic already rejects None for `field: str`
- Only write validators for custom business rules (e.g., email format, positive age)

### Rule 4: Always Provide Default Values
- ❌ Avoid `Field(...)` required fields
- ✅ Use `Field(default=...)` with sensible defaults
- Strings: `""` or `"unknown"`
- Integers/floats: `0` or `0.0`
- Lists: `default_factory=list`

### Rule 5: Time Fields Use Sentinel, Not None
```python
TIMESTAMP_NOT_SET: Final[float] = 0.0
timestamp: float = Field(default=TIMESTAMP_NOT_SET, ge=0.0)
```

### Rule 6: Encapsulate Calculations in Methods
```python
# ❌ BAD: External calculation
rate = (metrics.success / metrics.total) * 100

# ✅ GOOD: Encapsulated
rate = metrics.calculate_success_rate()
```

### Rule 7: Use Constants, Never Magic Numbers
```python
PERCENTAGE_MULTIPLIER: Final[float] = 100.0
STATUS_HEALTHY: Final[str] = "healthy"
```

### Rule 8: No hasattr/getattr on Pydantic Classes
- If field is defined, access directly
- If genuinely optional, use `field: Type | None` explicitly

### Rule 9: Parse at Boundaries, Use Models Internally
- `dict[str, Any]` only at system boundaries (wheel archives, index APIs, tool output)
- Use Pydantic models for all internal code
- Flow: `dict (boundary) → Pydantic (internal) → dict (boundary)`

### Rule 10: Use @computed_field for Derived Fields
```python
@computed_field
@property
def full_name(self) -> str:
    """Appears in JSON schema and OpenAPI docs."""
    return f"{self.first_name} {self.last_name}"
```

### Rule 11: Minimize `Any` — Type the Slice You Consume
When a component reads only part of a larger structure, model that slice
as a frozen model instead of passing `dict[str, Any]` around:

```python
# ❌ BAD: whole analyzer dict flows through untyped
def build_graph(self, classes: dict[str, dict[str, Any]]) -> ...

# ✅ GOOD: model the fields this component actually reads
class AnalyzedClass(BaseModel):
    model_config = ConfigDict(frozen=True)   # extra="ignore" by default
    bases: list[str] = Field(default_factory=list)
    methods: dict[str, AnalyzedMethod] = Field(default_factory=dict)

def build_graph(self, classes: Mapping[str, AnalyzedClass | dict[str, Any]]) -> ...
    typed = {k: AnalyzedClass.model_validate(v) for k, v in classes.items()}
```

- `extra="allow"` when unknown fields must pass through to the output
  (e.g. extracted patterns re-emitted to JSON); default ignore otherwise.
- `Model | dict[str, Any]` unions appear ONLY at the parse point; every
  function past it takes the model.
- Residual `Any` is legitimate only for true boundaries: wheel/metadata
  JSON, index API responses, subprocess output, click's result callback.

---

## Checklist

- [ ] No `| None` unless genuinely optional
- [ ] All fields have defaults
- [ ] Time fields use `0.0` sentinel with `ge=0.0`
- [ ] No `hasattr`/`getattr` on Pydantic instances
- [ ] Calculations in model methods
- [ ] `Final[type]` constants for magic values
- [ ] `@computed_field` for derived fields in responses
- [ ] No `dict[str, Any]` past the parse point — slice models instead
- [ ] Every remaining `Any` names a true external boundary

---

## Anti-Patterns to Reject

| Anti-Pattern | Fix |
|--------------|-----|
| `if obj.value else None` | Direct access: `obj.value` |
| `getattr(model, "field", "default")` | Direct: `model.field` |
| `hasattr(model, "field") and ...` | Direct: `model.field` |
| `model.count += 1` scattered | `model.increment()` method |
| `(success/total)*100` inline | `model.calculate_rate()` |

---

