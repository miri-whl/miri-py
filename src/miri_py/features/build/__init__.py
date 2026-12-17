"""`miri build`: generate, build the wheel, then add to its `.dist-info`.

A build regenerates the metadata first, runs the validator under
`--validate-first`, and scores the wheel under `--verify` and `--attest`:
three edges `tests/unit/test_layout.py` lists. The engine is the
`.dist-info` enhancement that runs after the wheel is built.

The public API: what the front ends and other features may import.
"""

from .engine import enhance_wheel
from .service import BuildJob, BuildPayload, NoteLevel

__all__ = [
    "BuildJob",
    "BuildPayload",
    "NoteLevel",
    "enhance_wheel",
]
