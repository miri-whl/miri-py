"""`miri init`: scaffold a project so `generate` has something to read.

Init writes the discovery block and the templates `generate` then reads,
an edge `tests/unit/test_layout.py` lists.

The public API: what the front ends and other features may import.
"""

from .engine import ProjectTemplates
from .service import InitJob, InitPayload

__all__ = ["InitJob", "InitPayload", "ProjectTemplates"]
