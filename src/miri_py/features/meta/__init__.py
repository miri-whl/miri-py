"""Meta: what miri says about itself.

`version`, `changelog`, `check-update`, `conformance`, `--describe`, and
the deprecated `upgrade-metadata`. The conformance service runs the score
feature's check families, an edge `tests/unit/test_layout.py` lists.

The public API: what the front ends and other features may import.
"""

from .service.changelog import changelog as release_changes
from .service.conformance import DrivableFamily, run_conformance
from .service.identity import DESCRIBE_CONFIG
from .service.update import SOURCE_REPOSITORY
from .service.update import check_update as compare_with_manifest
from .service.version import version_info

__all__ = [
    "DESCRIBE_CONFIG",
    "DrivableFamily",
    "SOURCE_REPOSITORY",
    "compare_with_manifest",
    "release_changes",
    "run_conformance",
    "version_info",
]
