"""Asking whether a path is a wheel — the two questions, named.

Thirteen sites asked this, and they had already split into two answers:

    path.is_file() and path.suffix == ".whl"   # seven sites
    path.suffix == ".whl"                      # six sites

They disagree for a path that does not exist, and for a *directory*
named `something.whl` — the first says no, the second yes. `linter/main.py`
used both forms.

Nobody chose that. The forms are kept apart here rather than collapsed,
because they genuinely answer different questions and picking one would
change behaviour at whichever half of the call sites lost:

* `names_a_wheel` is for dispatch — deciding which validator or analyzer
  handles a path, before anything is opened.
* `is_readable_wheel` is for the step before opening, where a name that
  is not a file is a reason to stop.

`BaseValidator._is_wheel_file` was the original owner, but the analyzers
do not inherit from it — a different hierarchy, so the method was
unreachable and each one wrote its own. That is why this is a module
function: both hierarchies can call it.
"""

from __future__ import annotations

from pathlib import Path
from typing import Final

WHEEL_SUFFIX: Final[str] = ".whl"


def names_a_wheel(path: Path) -> bool:
    """Whether the path's name says wheel, without touching the disk.

    Args:
        path: The path to test.

    Returns:
        True when the extension is `.whl`. Says nothing about whether
        anything exists there — use `is_readable_wheel` when that
        matters.
    """
    return path.suffix == WHEEL_SUFFIX


def is_readable_wheel(path: Path) -> bool:
    """Whether the path is a file that names a wheel.

    Args:
        path: The path to test.

    Returns:
        True when the path exists, is a regular file, and is named
        `.whl`. A directory named `something.whl` is False here and True
        under `names_a_wheel` — which is the whole reason both exist.
    """
    return path.is_file() and names_a_wheel(path)
