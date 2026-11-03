"""Writing a file so a reader never sees it half-written.

Every generated document goes through here. A metadata file that a
consumer reads mid-write is worse than one that is missing: a partial
JSON document fails to parse, and a partial one that happens to parse is
silently wrong.

Note for tests: patch these where they are *used*, not here. A caller
does `from .atomic import atomic_write_json`, which binds the name in the
caller's own module — patching this module leaves that binding untouched
and the patch quietly does nothing.
"""

from __future__ import annotations

import json
import os
import stat
import tempfile
from pathlib import Path
from typing import Final

from pydantic import JsonValue

#: What a world-readable file would be before the umask is applied.
#: `mkstemp` creates at 0600 by design, and `os.replace` carries that
#: mode onto the destination, so a generated file arrived unreadable to
#: anyone but its owner and an existing one silently lost group and
#: other read. The mode is then recorded in the wheel.
_WRITABLE_BY_ALL: Final[int] = 0o666


def _destination_mode(path: Path) -> int:
    """The mode the written file should end up with.

    An existing file keeps the mode it had: rewriting a document is no
    occasion to change who can read it. A new one gets what an ordinary
    `open(path, "w")` would have produced, which is `0o666` reduced by
    the process umask.

    Reading the umask means setting it, because the C API offers no
    other way; it is restored immediately. A process changing its umask
    on another thread during those two calls would see the interim
    value, which is the known cost of the only available spelling.

    Args:
        path: The destination file, which may not exist.

    Returns:
        The permission bits to apply.
    """
    try:
        return stat.S_IMODE(path.stat().st_mode)
    except OSError:
        current = os.umask(0)
        os.umask(current)
        return _WRITABLE_BY_ALL & ~current


def atomic_write_text(path: Path, text: str) -> None:
    """Write a file so an interrupt cannot leave a partial one.

    Open-truncate-write has a window in which the file on disk is neither
    the old content nor the new one. For metadata that window is worse
    than it sounds: a truncated `sdk-manifest.json` is not a failed run a
    caller retries, it is a corrupt document the next `miri score` reads
    and reports on. Writing to a sibling temporary and renaming closes
    the window — `os.replace` is atomic within a filesystem, so a reader
    sees the old file or the new one and never half of either
    (MIRI-CLI-043).

    The temporary is created in the destination directory rather than the
    system temp area, because a rename across filesystems is a copy and
    would reintroduce the window it exists to close.

    Args:
        path: The destination file.
        text: Its complete new contents.
    """
    path.parent.mkdir(parents=True, exist_ok=True)
    mode = _destination_mode(path)
    handle, temporary_name = tempfile.mkstemp(
        dir=str(path.parent), prefix=f".{path.name}.", suffix=".tmp"
    )
    temporary = Path(temporary_name)
    try:
        with os.fdopen(handle, "w", encoding="utf-8") as stream:
            stream.write(text)
            stream.flush()
            os.fsync(stream.fileno())
        # Before the rename, so the file is never briefly visible at the
        # destination with the temporary's 0600.
        os.chmod(temporary, mode)
        os.replace(temporary, path)
    except BaseException:
        # BaseException, not Exception: KeyboardInterrupt is the case this
        # function exists for, and leaving the temporary behind would be
        # the "temporary residue that blocks re-runs" the check names.
        temporary.unlink(missing_ok=True)
        raise


def atomic_write_json(path: Path, document: JsonValue) -> None:
    """Serialize a document and write it atomically.

    Args:
        path: The destination file.
        document: The document to write. `JsonValue` rather than `Any`:
            this function calls `json.dumps`, so anything it accepts
            must already be JSON — a model or a Path reaching here is a
            `TypeError` at the write, which is the last place anyone
            looks for it.
    """
    atomic_write_text(path, json.dumps(document, indent=2))
