"""Named shapes for the mappings this package passes around.

`dict[str, int]` says a mapping exists and nothing about what it means.
Fifteen functions returned one of three such shapes, and a reader had to
open each to learn whether the key was a severity name, a PEP number or
a file extension.

These are `TypeAlias`, not models, and the distinction is deliberate: a
tally is a mapping, and every consumer iterates it or looks one key up.
Wrapping that in a class would add a `.items()` passthrough and nothing
else. Where a mapping has a *closed* key set and behaviour of its own, it
gets a model instead — `AnalysisSummary` and `SupportBlock` are that
case.
"""

from __future__ import annotations

from typing import TypeAlias

# A count keyed by severity name, as the wire spells it ("error",
# "warning", …). Absent severities are omitted rather than zero-filled.
SeverityTally: TypeAlias = dict[str, int]

# A count keyed by PEP reference, e.g. "PEP 427". The key set is open:
# it is whatever the loaded rules cite.
PepTally: TypeAlias = dict[str, int]

# A count keyed by violation category name.
CategoryTally: TypeAlias = dict[str, int]

# A count keyed by file extension, e.g. ".json".
ExtensionTally: TypeAlias = dict[str, int]

# A short human-readable description keyed by the thing it describes —
# a scoring method name, a preset name.
Descriptions: TypeAlias = dict[str, str]

# A file's path keyed by its basename.
FilesByName: TypeAlias = dict[str, str]

# Whether each named tool was detected.
ToolPresence: TypeAlias = dict[str, bool]

# Whether each named document was written.
DocumentsWritten: TypeAlias = dict[str, bool]
