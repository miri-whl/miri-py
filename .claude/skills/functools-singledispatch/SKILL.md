---
name: functools-singledispatch
description: "Use when eliminating isinstance/type chains in Python, designing type-based function dispatch with functools.singledispatch, or refactoring polymorphism. Triggers: 'singledispatch', 'isinstance chain', 'polymorphism', 'functools'."
---


# functools.singledispatch Expert - Type-Based Function Dispatch

## Core Philosophy

**Polymorphism in Python often involves writing multiple methods for different types of input. `@singledispatch` enables function overloading based on the type of the first argument.**

Instead of long `isinstance()` chains or dictionary-based dispatch, use `@singledispatch` for clean, extensible, type-aware function dispatch.

**Benefits:**
- ✅ Simplifies function overloading
- ✅ Encourages type-aware design
- ✅ Eliminates isinstance chains
- ✅ Easy to extend (just add `@function.register(type)`)
- ✅ Each type handler is testable independently
- ✅ Better performance (dispatch table lookup vs multiple isinstance checks)

---

## Basic Pattern: Type-Based Function Dispatch

### ❌ WRONG - isinstance Chains

```python
# ❌ BAD: Multiple isinstance checks
def process(value):
    if isinstance(value, int):
        return f"Processing integer: {value}"
    elif isinstance(value, str):
        return f"Processing string: {value}"
    elif isinstance(value, list):
        return f"Processing list with {len(value)} items"
    elif isinstance(value, dict):
        return f"Processing dict with {len(value)} keys"
    else:
        raise NotImplementedError(f"Unsupported type: {type(value)}")
```

**Problems:**
- Hard to extend (modify existing function)
- Hard to test (all logic in one function)
- Hard to read (nested if/elif chains)
- Performance: O(n) isinstance checks

### ✅ RIGHT - @singledispatch Pattern

```python
from functools import singledispatch

@singledispatch
def process(value):
    """Default handler for unsupported types."""
    raise NotImplementedError(f"Unsupported type: {type(value)}")

@process.register
def _(value: int):
    """Process integer values."""
    return f"Processing integer: {value}"

@process.register
def _(value: str):
    """Process string values."""
    return f"Processing string: {value}"

@process.register
def _(value: list):
    """Process list values."""
    return f"Processing list with {len(value)} items"

@process.register
def _(value: dict):
    """Process dictionary values."""
    return f"Processing dict with {len(value)} keys"

# Usage
print(process(10))        # Output: Processing integer: 10
print(process("hello"))   # Output: Processing string: hello
print(process([1, 2, 3])) # Output: Processing list with 3 items
```

**Benefits:**
- ✅ Easy to extend (add new `@process.register`)
- ✅ Easy to test (each handler is separate)
- ✅ Clean and readable (no nested chains)
- ✅ Performance: O(1) dispatch table lookup

---

## Pattern 1: Serialization/Deserialization

### ❌ WRONG - isinstance Chain for Serialization

```python
# ❌ BAD: Multiple isinstance checks
def serialize_datetime_fields(data: Any) -> Any:
    if isinstance(data, datetime):
        return data.isoformat()
    if isinstance(data, dict):
        return {key: serialize_datetime_fields(value) for key, value in data.items()}
    if isinstance(data, (list, tuple)):
        return [serialize_datetime_fields(item) for item in data]
    return data
```

### ✅ RIGHT - singledispatch for Serialization

```python
from functools import singledispatch
from datetime import datetime
from typing import Any

@singledispatch
def serialize_datetime_fields(data: Any) -> Any:
    """Default handler: return data as-is."""
    return data

@serialize_datetime_fields.register
def _(data: datetime) -> str:
    """Serialize datetime to ISO format."""
    return data.isoformat()

@serialize_datetime_fields.register
def _(data: dict) -> dict[str, Any]:
    """Recursively serialize dict values."""
    return {key: serialize_datetime_fields(value) for key, value in data.items()}

@serialize_datetime_fields.register
def _(data: list) -> list[Any]:
    """Recursively serialize list items."""
    return [serialize_datetime_fields(item) for item in data]

@serialize_datetime_fields.register
def _(data: tuple) -> tuple[Any, ...]:
    """Recursively serialize tuple items."""
    return tuple(serialize_datetime_fields(item) for item in data)
```

**Benefits:**
- Each type handler is separate and testable
- Easy to add new types (e.g., `@serialize_datetime_fields.register(set)`)
- No nested if/elif chains
- Type hints make intent clear

---

## Pattern 2: Type Conversion/Validation

### ❌ WRONG - isinstance Chain for Conversion

```python
# ❌ BAD: Multiple isinstance checks
def convert_to_string(value):
    if isinstance(value, str):
        return value
    elif isinstance(value, int):
        return str(value)
    elif isinstance(value, float):
        return str(value)
    elif isinstance(value, bool):
        return str(value).lower()
    elif isinstance(value, (list, tuple)):
        return ", ".join(str(item) for item in value)
    else:
        raise TypeError(f"Cannot convert {type(value)} to string")
```

### ✅ RIGHT - singledispatch for Conversion

```python
from functools import singledispatch
from typing import Any

@singledispatch
def convert_to_string(value: Any) -> str:
    """Default handler: raise error for unsupported types."""
    raise TypeError(f"Cannot convert {type(value).__name__} to string")

@convert_to_string.register
def _(value: str) -> str:
    """String values are already strings."""
    return value

@convert_to_string.register
def _(value: int) -> str:
    """Convert integer to string."""
    return str(value)

@convert_to_string.register
def _(value: float) -> str:
    """Convert float to string."""
    return str(value)

@convert_to_string.register
def _(value: bool) -> str:
    """Convert boolean to lowercase string."""
    return str(value).lower()

@convert_to_string.register
def _(value: list) -> str:
    """Convert list to comma-separated string."""
    return ", ".join(str(item) for item in value)

@convert_to_string.register
def _(value: tuple) -> str:
    """Convert tuple to comma-separated string."""
    return ", ".join(str(item) for item in value)
```

---

## Pattern 3: Formatting/Display

### ❌ WRONG - isinstance Chain for Formatting

```python
# ❌ BAD: Multiple isinstance checks
def format_value(value):
    if isinstance(value, datetime):
        return value.strftime("%Y-%m-%d %H:%M:%S")
    elif isinstance(value, timedelta):
        return str(value)
    elif isinstance(value, Decimal):
        return f"{value:.2f}"
    elif isinstance(value, (int, float)):
        return f"{value:,}"
    else:
        return str(value)
```

### ✅ RIGHT - singledispatch for Formatting

```python
from functools import singledispatch
from datetime import datetime, timedelta
from decimal import Decimal
from typing import Any

@singledispatch
def format_value(value: Any) -> str:
    """Default handler: convert to string."""
    return str(value)

@format_value.register
def _(value: datetime) -> str:
    """Format datetime as YYYY-MM-DD HH:MM:SS."""
    return value.strftime("%Y-%m-%d %H:%M:%S")

@format_value.register
def _(value: timedelta) -> str:
    """Format timedelta as string."""
    return str(value)

@format_value.register
def _(value: Decimal) -> str:
    """Format Decimal with 2 decimal places."""
    return f"{value:.2f}"

@format_value.register
def _(value: int) -> str:
    """Format integer with thousand separators."""
    return f"{value:,}"

@format_value.register
def _(value: float) -> str:
    """Format float with thousand separators."""
    return f"{value:,}"
```

---

## Pattern 4: Instance Methods with @singledispatchmethod

### ❌ WRONG - isinstance Chain in Method

```python
# ❌ BAD: isinstance chain in instance method
class DataProcessor:
    def process(self, value):
        if isinstance(value, int):
            return self._process_int(value)
        elif isinstance(value, str):
            return self._process_str(value)
        elif isinstance(value, dict):
            return self._process_dict(value)
        else:
            raise TypeError(f"Unsupported type: {type(value)}")
```

### ✅ RIGHT - @singledispatchmethod for Instance Methods

```python
from functools import singledispatchmethod
from typing import Any

class DataProcessor:
    @singledispatchmethod
    def process(self, value: Any):
        """Default handler: raise error for unsupported types."""
        raise TypeError(f"Unsupported type: {type(value).__name__}")

    @process.register
    def _(self, value: int):
        """Process integer values."""
        return self._process_int(value)

    @process.register
    def _(self, value: str):
        """Process string values."""
        return self._process_str(value)

    @process.register
    def _(self, value: dict):
        """Process dictionary values."""
        return self._process_dict(value)

    def _process_int(self, value: int) -> int:
        """Internal method for processing integers."""
        return value * 2

    def _process_str(self, value: str) -> str:
        """Internal method for processing strings."""
        return value.upper()

    def _process_dict(self, value: dict) -> dict:
        """Internal method for processing dictionaries."""
        return {k.upper(): v for k, v in value.items()}
```

**Key Difference:**
- Use `@singledispatch` for **module-level functions**
- Use `@singledispatchmethod` for **instance methods**

---

## Pattern 5: Registering Abstract Base Classes

### ✅ Registering ABCs for Multiple Types

```python
from functools import singledispatch
from collections.abc import Sequence, Mapping
from typing import Any

@singledispatch
def process_collection(value: Any) -> str:
    """Default handler."""
    return f"Unknown collection type: {type(value).__name__}"

@process_collection.register
def _(value: Sequence) -> str:
    """Handle any sequence (list, tuple, str, etc.)."""
    return f"Sequence with {len(value)} items"

@process_collection.register
def _(value: Mapping) -> str:
    """Handle any mapping (dict, etc.)."""
    return f"Mapping with {len(value)} keys"

# Usage
print(process_collection([1, 2, 3]))      # Sequence with 3 items
print(process_collection((1, 2, 3)))      # Sequence with 3 items
print(process_collection("hello"))        # Sequence with 5 items
print(process_collection({"a": 1}))      # Mapping with 1 keys
```

**Note:** ABCs are matched by `isinstance()`, so they work with inheritance.

---

## Pattern 6: Registering Multiple Types at Once

### ✅ Registering Multiple Concrete Types

```python
from functools import singledispatch
from typing import Any

@singledispatch
def process_numeric(value: Any) -> float:
    """Default handler."""
    raise TypeError(f"Cannot process {type(value).__name__} as numeric")

@process_numeric.register(int)
@process_numeric.register(float)
def _(value: int | float) -> float:
    """Handle both int and float."""
    return float(value)

# Usage
print(process_numeric(10))     # 10.0
print(process_numeric(3.14))   # 3.14
```

**Note:** You can stack multiple `@register` decorators for the same handler.

---

## When to Use @singledispatch

### ✅ Use @singledispatch When:

1. **3+ isinstance checks** in a single function
   ```python
   # ✅ GOOD: 3+ type checks → use singledispatch
   if isinstance(x, int): ...
   elif isinstance(x, str): ...
   elif isinstance(x, dict): ...
   ```

2. **Function overloading** based on first argument type
   ```python
   # ✅ GOOD: Same function name, different types
   def process(value): ...
   ```

3. **Extensibility** is important (adding new types later)
   ```python
   # ✅ GOOD: Easy to extend
   @process.register
   def _(value: MyNewType): ...
   ```

4. **Type-aware design** is desired
   ```python
   # ✅ GOOD: Type hints make intent clear
   @process.register
   def _(value: int): ...
   ```

### ❌ Don't Use @singledispatch When:

1. **Single type check** (just use if/else)
   ```python
   # ❌ BAD: Only 1-2 types, singledispatch is overkill
   if isinstance(x, int):
       return x * 2
   else:
       return x
   ```

2. **Type checking is not the primary concern**
   ```python
   # ❌ BAD: Logic is about value, not type
   if value > 0:
       return "positive"
   elif value < 0:
       return "negative"
   ```

3. **Method dispatch** (use polymorphism/ABCs instead)
   ```python
   # ❌ BAD: Use polymorphism instead
   class Animal:
       def speak(self): ...
   class Dog(Animal):
       def speak(self): ...
   ```

---

## Common Anti-Patterns to Avoid

### ❌ Anti-Pattern 1: Mixing singledispatch with isinstance

```python
# ❌ BAD: Still using isinstance inside handlers
@singledispatch
def process(value):
    return "unknown"

@process.register
def _(value: int):
    if isinstance(value, (int, float)):  # ❌ Redundant!
        return str(value)
    return "not numeric"
```

**Fix:** Use separate handlers for each type.

### ❌ Anti-Pattern 2: Not Providing Default Handler

```python
# ❌ BAD: No default handler
@singledispatch
def process(value):
    pass  # ❌ Silent failure!

# ✅ GOOD: Explicit default handler
@singledispatch
def process(value):
    raise NotImplementedError(f"Unsupported type: {type(value)}")
```

### ❌ Anti-Pattern 3: Using singledispatch for Value-Based Logic

```python
# ❌ BAD: Logic is about value, not type
@singledispatch
def categorize(value):
    if value > 0:  # ❌ This is value-based, not type-based!
        return "positive"
    return "negative"

# ✅ GOOD: Use regular if/else for value-based logic
def categorize(value):
    if value > 0:
        return "positive"
    return "negative"
```

---

## Performance Considerations

### Performance Comparison

```python
# ❌ isinstance chain: O(n) worst case
def process_isinstance(value):
    if isinstance(value, int):      # Check 1
        return "int"
    elif isinstance(value, str):    # Check 2
        return "str"
    elif isinstance(value, dict):   # Check 3
        return "dict"
    # ... 10 more checks = O(10) worst case

# ✅ singledispatch: O(1) average case
@singledispatch
def process_dispatch(value):
    return "unknown"

# Dispatch table lookup is O(1) hash lookup
```

**Performance Benefits:**
- ✅ Dispatch table lookup: O(1) average case
- ✅ isinstance chain: O(n) worst case (n = number of checks)
- ✅ Better for functions with many type handlers

---

## Migration Guide: isinstance → singledispatch

### Step 1: Identify isinstance Chains

```python
# Find functions with 3+ isinstance checks
def process(value):
    if isinstance(value, int): ...
    elif isinstance(value, str): ...
    elif isinstance(value, dict): ...
```

### Step 2: Convert to singledispatch

```python
from functools import singledispatch

@singledispatch
def process(value):
    raise NotImplementedError(f"Unsupported type: {type(value)}")

@process.register
def _(value: int):
    # Original int handler code
    ...

@process.register
def _(value: str):
    # Original str handler code
    ...

@process.register
def _(value: dict):
    # Original dict handler code
    ...
```

### Step 3: Update Tests

```python
# ✅ GOOD: Test each handler independently
def test_process_int():
    assert process(10) == "Processing integer: 10"

def test_process_str():
    assert process("hello") == "Processing string: hello"

def test_process_unsupported():
    with pytest.raises(NotImplementedError):
        process(None)
```

---

## Worked Examples

### Example 1: Serialization Utilities

```python
from functools import singledispatch
from datetime import datetime
from typing import Any

@singledispatch
def serialize_datetime_fields(data: Any) -> Any:
    """Default handler: return data as-is."""
    return data

@serialize_datetime_fields.register
def _(data: datetime) -> str:
    """Serialize datetime to ISO format."""
    return data.isoformat()

@serialize_datetime_fields.register
def _(data: dict) -> dict[str, Any]:
    """Recursively serialize dict values."""
    return {key: serialize_datetime_fields(value) for key, value in data.items()}

@serialize_datetime_fields.register
def _(data: list) -> list[Any]:
    """Recursively serialize list items."""
    return [serialize_datetime_fields(item) for item in data]
```

### Example 2: Condition Dispatcher (Dictionary-Based Alternative)

**Note:** Dictionary-based dispatch is a similar pattern; `@singledispatch` is usually the cleaner form:

```python
# Current: Dictionary-based dispatch
class ConditionDispatcher:
    def __init__(self):
        self._evaluators: dict[type, Callable] = {
            PolicyCondition: self._evaluate_policy,
            ThresholdCondition: self._evaluate_threshold,
        }

# Future: singledispatch pattern
@singledispatch
def evaluate_condition(condition: Any, context: RuleEvaluationContext) -> bool:
    raise NotImplementedError(f"Unsupported condition type: {type(condition)}")

@evaluate_condition.register
def _(condition: PolicyCondition, context: RuleEvaluationContext) -> bool:
    return policy_checker.check(condition, context)

@evaluate_condition.register
def _(condition: ThresholdCondition, context: RuleEvaluationContext) -> bool:
    return threshold_evaluator.evaluate(condition, context)
```

---

## Checklist for singledispatch Usage

Before using `@singledispatch`, verify:

- [ ] Function has **3+ isinstance checks** (or will have soon)
- [ ] Logic is **type-based**, not value-based
- [ ] Function is **module-level** (use `@singledispatch`) or **instance method** (use `@singledispatchmethod`)
- [ ] **Default handler** is provided (raise error or return sensible default)
- [ ] Each handler has **clear type hints**
- [ ] Each handler has **docstring** explaining its purpose
- [ ] **Tests** cover each handler independently

---

## Summary

**Key Principles:**

1. ✅ Use `@singledispatch` for **3+ isinstance checks**
2. ✅ Use `@singledispatchmethod` for **instance methods**
3. ✅ Always provide a **default handler** (raise error or return default)
4. ✅ Each handler should have **type hints** and **docstrings**
5. ✅ Test each handler **independently**

**Benefits:**

- ✅ **Extensibility**: Add new types without modifying existing code
- ✅ **Testability**: Each handler is a separate, testable function
- ✅ **Readability**: No nested if/elif chains
- ✅ **Performance**: O(1) dispatch table lookup vs O(n) isinstance checks
- ✅ **Type Safety**: Type hints make intent clear

**When NOT to use:**

- ❌ Single or double type check (use if/else)
- ❌ Value-based logic (use if/else)
- ❌ Method dispatch (use polymorphism/ABCs)

---

## References

- **Python `functools.singledispatch`**: https://docs.python.org/3/library/functools.html#functools.singledispatch
- **Python `functools.singledispatchmethod`**: https://docs.python.org/3/library/functools.html#functools.singledispatchmethod
- **Stackademic Article**: https://blog.stackademic.com/pythons-functools-library-the-hidden-gem-for-advanced-programming-a4622a3f81b8

---

**Status**: ✅ ACTIVE RULE
**Applies to**: All Python code (production + tests)
