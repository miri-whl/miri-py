"""Re-export shim: the aliases moved to miri_framework in Stage B2.

Every dotted path that ever worked keeps working — a move is not a
reason to break a name an agent has already been told about. New code
imports from `miri_framework.json_types` directly.
"""

from miri_framework.json_types import JsonDocument as JsonDocument
from miri_framework.json_types import JsonObject as JsonObject
from miri_framework.json_types import JsonValue as JsonValue
