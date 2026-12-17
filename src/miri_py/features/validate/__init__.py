"""`miri validate` and `miri check`: hold a project to the standard's layout.

`validate` checks the metadata documents against the vendored schemas and
the project's structure; `check` is its quick form. `build --validate-first`
runs the validator, an edge `tests/unit/test_layout.py` lists.

The public API: what the front ends and other features may import.
"""

from .engine.schema_loader import SchemaLoader
from .engine.validator import MiriValidator
from .service.check import CheckPayload, quick_check
from .service.validate import ValidationPayload, validate_project

__all__ = [
    "CheckPayload",
    "MiriValidator",
    "SchemaLoader",
    "ValidationPayload",
    "quick_check",
    "validate_project",
]
