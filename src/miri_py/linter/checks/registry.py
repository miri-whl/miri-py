"""Re-export shim: `registry` moved to miri_framework (Stage B2).

Existing dotted paths keep working; new code imports from
miri_framework.engine.registry directly.
"""

from miri_framework.engine.registry import CheckRegistry as CheckRegistry
from miri_framework.engine.registry import CheckRegistryError as CheckRegistryError
from miri_framework.engine.registry import get_registry as get_registry
