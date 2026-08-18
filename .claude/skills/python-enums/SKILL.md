---
name: python-enums
description: "Use when designing Python enums — StrEnum/IntEnum, custom data enums, enum-based dispatch, replacing string constants. Triggers: 'enum', 'StrEnum', 'IntEnum', 'auto()'."
---


# Python Enum Expert - Advanced Patterns & Best Practices

## Core Philosophy

**Enums are more than simple constants. They can encapsulate data, behavior, and relationships.**

The "Enum Trick" transforms enums from simple labels into powerful, self-contained data structures that:
- ✅ Eliminate magic strings/numbers
- ✅ Centralize related logic
- ✅ Provide type safety
- ✅ Self-document through names
- ✅ Enable IDE autocompletion

---

## The Enum Trick: Custom Data Enums

### Basic Pattern: Multiple Values per Member

Instead of just storing a single value, store **multiple related pieces of data**:

```python
from enum import Enum

class HTTPStatus(Enum):
    """HTTP status codes with associated metadata."""

    OK = (200, "Success", "Request completed successfully")
    NOT_FOUND = (404, "Not Found", "Resource not found")
    SERVER_ERROR = (500, "Internal Server Error", "Server encountered an error")

    def __init__(self, code: int, message: str, description: str):
        """Initialize enum member with multiple attributes."""
        self.code = code
        self.message = message
        self.description = description

    def is_error(self) -> bool:
        """Check if this status represents an error."""
        return self.code >= 400

    def is_success(self) -> bool:
        """Check if this status represents success."""
        return 200 <= self.code < 300

# Usage
status = HTTPStatus.NOT_FOUND
print(status.code)        # 404
print(status.message)     # "Not Found"
print(status.description) # "Resource not found"
print(status.is_error())  # True
```

### Why This Pattern Is Powerful

**Before (scattered data):**
```python
# ❌ BAD: Magic numbers, scattered logic
if response.status_code == 404:
    error_msg = "Not Found"
    description = "Resource not found"
    is_error = True

# ❌ BAD: Dictionary lookups, no type safety
STATUS_CODES = {
    200: {"message": "Success", "is_error": False},
    404: {"message": "Not Found", "is_error": True},
}
```

**After (centralized, type-safe):**
```python
# ✅ GOOD: Single source of truth, type-safe
status = HTTPStatus.NOT_FOUND
if status.is_error():
    handle_error(status.message, status.description)
```

---

## Advanced Patterns

### Pattern 1: State Machines with Metadata

```python
from enum import Enum

class OrderStatus(Enum):
    """Order lifecycle states with transition metadata."""

    PENDING = ("pending", "Order created, awaiting payment")
    CONFIRMED = ("confirmed", "Payment received, order confirmed")
    PROCESSING = ("processing", "Order being prepared")
    SHIPPED = ("shipped", "Order shipped to customer")
    DELIVERED = ("delivered", "Order delivered successfully")
    CANCELLED = ("cancelled", "Order cancelled")

    def __init__(self, value: str, description: str):
        self.value = value
        self.description = description

    def can_transition_to(self, new_status: "OrderStatus") -> bool:
        """Check if transition to new status is valid."""
        transitions = {
            OrderStatus.PENDING: [OrderStatus.CONFIRMED, OrderStatus.CANCELLED],
            OrderStatus.CONFIRMED: [OrderStatus.PROCESSING, OrderStatus.CANCELLED],
            OrderStatus.PROCESSING: [OrderStatus.SHIPPED, OrderStatus.CANCELLED],
            OrderStatus.SHIPPED: [OrderStatus.DELIVERED],
            OrderStatus.DELIVERED: [],  # Terminal state
            OrderStatus.CANCELLED: [],  # Terminal state
        }
        return new_status in transitions.get(self, [])

    def is_terminal(self) -> bool:
        """Check if this is a terminal state."""
        return self in (OrderStatus.DELIVERED, OrderStatus.CANCELLED)

# Usage
current = OrderStatus.PENDING
if current.can_transition_to(OrderStatus.CONFIRMED):
    process_confirmation()
```

### Pattern 2: Configuration Enums

```python
from enum import Enum

class Environment(Enum):
    """Environment configuration with all related settings."""

    DEVELOPMENT = (
        "development",
        "localhost",
        8000,
        True,  # debug
        "dev.log"
    )
    STAGING = (
        "staging",
        "staging.example.com",
        443,
        False,
        "staging.log"
    )
    PRODUCTION = (
        "production",
        "api.example.com",
        443,
        False,
        "production.log"
    )

    def __init__(
        self,
        name: str,
        host: str,
        port: int,
        debug: bool,
        log_file: str
    ):
        self.name = name
        self.host = host
        self.port = port
        self.debug = debug
        self.log_file = log_file

    def get_api_url(self) -> str:
        """Get full API URL for this environment."""
        protocol = "http" if self.debug else "https"
        return f"{protocol}://{self.host}:{self.port}"

# Usage
env = Environment.PRODUCTION
config = {
    "host": env.host,
    "port": env.port,
    "debug": env.debug,
    "api_url": env.get_api_url(),
}
```

### Pattern 3: Permissions with Access Levels

```python
from enum import Enum

class UserRole(Enum):
    """User roles with permission levels and display names."""

    ADMIN = ("admin", 100, "Administrator", ["read", "write", "delete", "admin"])
    EDITOR = ("editor", 50, "Editor", ["read", "write"])
    VIEWER = ("viewer", 10, "Viewer", ["read"])
    GUEST = ("guest", 0, "Guest", [])

    def __init__(
        self,
        value: str,
        level: int,
        display_name: str,
        permissions: list[str]
    ):
        self.value = value
        self.level = level
        self.display_name = display_name
        self.permissions = permissions

    def has_permission(self, permission: str) -> bool:
        """Check if role has specific permission."""
        return permission in self.permissions

    def can_access(self, other_role: "UserRole") -> bool:
        """Check if this role can access resources of another role."""
        return self.level >= other_role.level

# Usage
role = UserRole.EDITOR
if role.has_permission("write"):
    allow_edit()
```

---

## Enum Types: When to Use Which

### StrEnum (Python 3.11+)

**Use when:** You need string values that serialize naturally to JSON/strings.

```python
from enum import StrEnum

class Status(StrEnum):
    ACTIVE = "active"
    INACTIVE = "inactive"

# Automatically converts to string
str(Status.ACTIVE)  # "active"
Status.ACTIVE == "active"  # True (with StrEnum)
```

### IntEnum

**Use when:** You need integer values (rare, prefer StrEnum).

```python
from enum import IntEnum

class Priority(IntEnum):
    LOW = 1
    MEDIUM = 2
    HIGH = 3

Priority.HIGH > Priority.LOW  # True (can compare)
```

### Standard Enum

**Use when:** You need custom data (the "Enum Trick").

```python
from enum import Enum

class HTTPStatus(Enum):
    OK = (200, "Success")

    def __init__(self, code: int, message: str):
        self.code = code
        self.message = message
```

---

## Integration with Pydantic

### Using Enums in Pydantic Models

```python
from enum import Enum
from pydantic import BaseModel

class OrderStatus(Enum):
    PENDING = "pending"
    CONFIRMED = "confirmed"
    SHIPPED = "shipped"

class Order(BaseModel):
    id: int
    status: OrderStatus  # Type-safe enum field

    class Config:
        use_enum_values = True  # Serialize as values, not names

# Usage
order = Order(id=1, status=OrderStatus.PENDING)
order.model_dump()  # {"id": 1, "status": "pending"}
```

### Custom Data Enums with Pydantic

```python
from enum import Enum
from pydantic import BaseModel, field_validator

class HTTPStatus(Enum):
    OK = (200, "Success")
    NOT_FOUND = (404, "Not Found")

    def __init__(self, code: int, message: str):
        self.code = code
        self.message = message

class APIResponse(BaseModel):
    status: HTTPStatus
    data: dict

    @field_validator("status", mode="before")
    @classmethod
    def validate_status(cls, v):
        """Convert status code to enum."""
        if isinstance(v, int):
            for status in HTTPStatus:
                if status.code == v:
                    return status
        return v

# Usage
response = APIResponse(status=HTTPStatus.OK, data={})
# Or from API response
response = APIResponse(status=200, data={})  # Auto-converts
```

---

## Best Practices

### ✅ DO: Use Enums for Closed Sets

```python
# ✅ GOOD: Finite, well-defined set
class LogLevel(Enum):
    DEBUG = "debug"
    INFO = "info"
    WARNING = "warning"
    ERROR = "error"
```

### ❌ DON'T: Use Enums for Open Sets

```python
# ❌ BAD: Field names are open-ended
class FieldName(Enum):
    ID = "id"
    NAME = "name"
    # What about "email", "phone", etc.? Use constants instead!
```

### ✅ DO: Add Methods for Related Logic

```python
class Status(Enum):
    ACTIVE = "active"
    INACTIVE = "inactive"

    def is_active(self) -> bool:
        """Encapsulate status logic."""
        return self == Status.ACTIVE
```

### ❌ DON'T: Scatter Logic Outside Enum

```python
# ❌ BAD: Logic scattered
def is_active(status: str) -> bool:
    return status == "active"

# ✅ GOOD: Logic in enum
status.is_active()
```

### ✅ DO: Use Descriptive Names

```python
# ✅ GOOD: Clear intent
class PaymentMethod(Enum):
    CREDIT_CARD = "credit_card"
    BANK_TRANSFER = "bank_transfer"

# ❌ BAD: Unclear
class PaymentMethod(Enum):
    CC = "cc"
    BT = "bt"
```

---

## Common Anti-Patterns

### Anti-Pattern 1: Magic Strings Instead of Enums

```python
# ❌ BAD: Magic strings, typos pass silently
def process_order(status: str):
    if status == "pendng":  # Typo!
        pass

# ✅ GOOD: Type-safe enum
def process_order(status: OrderStatus):
    if status == OrderStatus.PENDING:  # IDE autocomplete, type error if typo
        pass
```

### Anti-Pattern 2: Dictionaries Instead of Enums

```python
# ❌ BAD: No type safety, no IDE support
STATUSES = {
    "pending": {"color": "yellow", "can_cancel": True},
    "confirmed": {"color": "green", "can_cancel": False},
}

# ✅ GOOD: Type-safe enum with data
class OrderStatus(Enum):
    PENDING = ("pending", "yellow", True)
    CONFIRMED = ("confirmed", "green", False)

    def __init__(self, value: str, color: str, can_cancel: bool):
        self.value = value
        self.color = color
        self.can_cancel = can_cancel
```

### Anti-Pattern 3: Constants Instead of Enums

```python
# ❌ BAD: No type safety, can pass any string
STATUS_PENDING = "pending"
STATUS_CONFIRMED = "confirmed"

def set_status(status: str):  # Accepts any string!
    pass

# ✅ GOOD: Type-safe enum
class Status(Enum):
    PENDING = "pending"
    CONFIRMED = "confirmed"

def set_status(status: Status):  # Only accepts Status enum
    pass
```

---

## When to Use Enums vs Constants

### Use Enums When (CSTE Rule):

- ✅ **C**losed, finite set (values rarely change)
- ✅ **S**emantic unity (all values describe same concept)
- ✅ **T**ype-safe parameters (functions should reject invalid values)
- ✅ **E**xhaustive handling (match/switch on all cases)

**Examples:** Status values, user roles, order states, log levels

### Use Constants When:

- ✅ Open sets (values might expand)
- ✅ Cross-domain values (used in different contexts)
- ✅ Simple string/int values (no grouping needed)
- ✅ Dictionary keys, field names, HTTP codes

**Examples:** Field names (`FIELD_ID`), HTTP codes (`HTTP_200_OK`), configuration keys

---

## Real-World Examples

### Example 1: Analyzer Types (From Codebase)

```python
from enum import Enum

class AnalyzerType(str, Enum):
    """Analyzer types with string values for serialization."""

    BASE = "base"
    AI = "ai"
    BRUTEFORCE = "bruteforce"
    PRINTER = "printer"

    # Could extend with metadata:
    # BASE = ("base", "Base wheel analyzer", True)  # enabled by default
    # def __init__(self, value: str, description: str, enabled: bool):
    #     self.value = value
    #     self.description = description
    #     self.enabled = enabled
```

### Example 2: HTTP Status with Custom Data

```python
from enum import Enum

class HTTPStatus(Enum):
    """HTTP status codes with full metadata."""

    OK = (200, "OK", "Success")
    CREATED = (201, "Created", "Resource created")
    BAD_REQUEST = (400, "Bad Request", "Invalid request")
    NOT_FOUND = (404, "Not Found", "Resource not found")
    SERVER_ERROR = (500, "Internal Server Error", "Server error")

    def __init__(self, code: int, reason: str, description: str):
        self.code = code
        self.reason = reason
        self.description = description

    def is_success(self) -> bool:
        """2xx status codes."""
        return 200 <= self.code < 300

    def is_client_error(self) -> bool:
        """4xx status codes."""
        return 400 <= self.code < 500

    def is_server_error(self) -> bool:
        """5xx status codes."""
        return 500 <= self.code < 600

    def to_dict(self) -> dict:
        """Convert to dictionary for API responses."""
        return {
            "code": self.code,
            "reason": self.reason,
            "description": self.description,
        }
```

---

## Summary

**The Enum Trick transforms enums from simple constants into powerful data structures:**

1. **Store multiple values** - Use tuples and `__init__` to attach metadata
2. **Add methods** - Encapsulate related logic within the enum
3. **Eliminate magic values** - Replace strings/numbers with type-safe enums
4. **Self-document** - Names convey meaning, IDE provides autocomplete
5. **Type safety** - Catch errors at development time, not runtime

**Key Takeaway:** If you have related data and logic, consider putting it in an enum rather than scattering it across dictionaries, constants, or utility functions.

---

## References

- [The Enum Trick Every Python Developer Needs to Master](https://medium.com/the-pythonworld/the-enum-trick-every-python-developer-needs-to-master-4b39cb6ad92c)
- [Python Enum Documentation](https://docs.python.org/3/library/enum.html)
- [Real Python: Python Enums](https://realpython.com/python-enum/)
