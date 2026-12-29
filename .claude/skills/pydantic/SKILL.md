---
name: pydantic
description: "Use when working with Pydantic V2 models — @field_validator, model_config, validation, serialization, encapsulation patterns. Triggers: 'pydantic', 'BaseModel', 'field_validator', 'model_config'."
---


# Pydantic Expert - Project-Specific Patterns

**Core Philosophy**: Pydantic provides compile-time guarantees. Trust them. Don't write defensive code.

## Project Reference Files

- @src/miri_py/features/score/engine/models.py — result and violation models
- @src/miri_py/constants/ — sentinel values and constants

---

## Project Rules Summary

### Rule 1: Trust Pydantic Type Guarantees
- ❌ No `if user.name is not None:` checks on guaranteed fields
- ❌ No `getattr(user, "age", 0)` on Pydantic models
- ❌ No `hasattr(user, "name")` on typed classes
- ✅ Direct access: `print(user.name)`, `age = user.age`

### Rule 2: `| None` on a Field Only When None Says Something
A field may be `X | None` when None carries a meaning that no value of `X`
can. Where None would mean nothing, use a sentinel. Four meanings qualify:

- A score, count or verdict nobody took. Zero is a measurement, so a `0`
  default claims a result nobody produced.
- A key the producer left out of `pyproject.toml` or an input document,
  where leaving it out and setting it to the default behave differently.
- Something the source does not have: a docstring, a return annotation, a
  default value.
- An optional key in a published document. `exclude_none` and
  `exclude_unset` drop a None key from the output. A `""` or `[]` default
  would publish an empty value instead, and a schema may reject it.

```python
# ❌ BAD: None never happens, so the union only adds a check
cache_dir: Path | None = Field(default=DEFAULT_CACHE_DIR)

# ✅ GOOD
cache_dir: Path = Field(default=DEFAULT_CACHE_DIR)

# ❌ BAD: a sentinel that claims a measurement
vulnerability_count: int = Field(default=0)    # also what "nobody scanned" says

# ✅ GOOD: absent means not measured
vulnerability_count: int | None = Field(default=None, ge=0)
```

A function that returns a model is a different case. Return `Model.empty()`
so each caller can skip the None check
(`engineering-standards/docs/sentinel-pattern.mdc`).

### Rule 3: Validators Only for Business Logic
- Pydantic already rejects None for `field: str`
- Only write validators for custom business rules (e.g., email format, positive age)

### Rule 4: Always Provide Default Values
- ❌ Avoid `Field(...)` required fields
- ✅ Use `Field(default=...)` with sensible defaults
- Strings: `""` or `"unknown"`
- Integers/floats: `0` or `0.0` for a tally that starts at zero; `None` for a
  measurement that may never be taken (Rule 2)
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

- [ ] `| None` only for one of the four meanings in Rule 2
- [ ] No `0` default on a measurement that may not have been taken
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

