"""`miri generate`: write a project's agent metadata from its source.

The parsers read the source, the builders turn what they find into the
standard's documents, and the generator plans and writes them. `init`
writes the discovery block this feature reads, and `build` regenerates
before it packs the wheel: both are edges `tests/unit/test_layout.py` lists.

The public API: what the front ends and other features may import.
"""

from .engine.analyzer import CodeAnalyzer
from .engine.generation.templates import ArtifactTemplate, discovery_marker
from .engine.generator import MetadataGenerator, PlannedDocument
from .service import GenerateJob, GeneratePayload, recorded_version

__all__ = [
    "ArtifactTemplate",
    "CodeAnalyzer",
    "GenerateJob",
    "GeneratePayload",
    "MetadataGenerator",
    "PlannedDocument",
    "discovery_marker",
    "recorded_version",
]
