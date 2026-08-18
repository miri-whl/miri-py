"""Vendored MIRI Standard check definitions and their runtime registry.

Vocabulary (per the standard): a requirement in a spec is verified by a
*check* (one YAML per check, `MIRI-PY-NNN`); each failure instance is a
*violation*. Severity and violation units are committee-assigned — this
package only loads them, never defines them.
"""

from .models import (
    CheckDefinition,
    CheckProvenance,
    CheckStatus,
    Level,
    Severity,
    SeveritySpec,
)
from .registry import CheckRegistry, CheckRegistryError, get_registry

__all__ = [
    "CheckDefinition",
    "CheckProvenance",
    "CheckRegistry",
    "CheckRegistryError",
    "CheckStatus",
    "Level",
    "Severity",
    "SeveritySpec",
    "get_registry",
]
