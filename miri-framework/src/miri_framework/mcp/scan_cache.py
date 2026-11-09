"""Keeping a parsed scan between processes.

The in-memory cache in `source.py` makes the second `resolve` in one
MCP session free. It does nothing for the CLI, which starts a process,
parses the whole package to settle a dozen symbols and exits. A
consumer team measured that as 4.1 of 6.2 seconds on a 1,860-module
SDK, and the part of it that remains after the inheritance pass was
made linear is the parse itself (reported as V8).

Revalidating the stored scan costs about a ninth of re-parsing: 0.025s
against 0.229s on this package. That ratio is what justifies a file on
disk; the numbers are in the commit that added this.

Three rules hold it together:

* The key is the same source fingerprint the in-memory cache uses, so
  a package that changed is re-parsed rather than answered from a
  stale file.
* Every failure is silent and falls back to parsing. A cache that
  raises is worse than no cache, and this one sits under an operation
  whose whole job is to answer honestly about someone else's package.
* Nothing here reads or writes inside the package being scanned. The
  file goes in the user's own cache directory, under a name derived
  from a hash of the package path rather than from the path itself.
"""

from __future__ import annotations

import hashlib
import os
from pathlib import Path
from typing import Final

#: Where scans are kept, matching `miri_py.constants.config`'s
#: DEFAULT_CACHE_DIR. Named here rather than imported: the framework
#: may not import the product (`scripts/import_direction_audit.py`).
CACHE_HOME_VARIABLE: Final[str] = "XDG_CACHE_HOME"
CACHE_VENDOR: Final[str] = "miri-py"
CACHE_SECTION: Final[str] = "scans"
CACHE_SUFFIX: Final[str] = ".json"
#: Set to anything non-empty to parse every time.
DISABLE_VARIABLE: Final[str] = "MIRI_NO_SCAN_CACHE"
#: How many characters of the digest name the file. Long enough that
#: two packages do not collide, short enough to read in a directory
#: listing.
DIGEST_LENGTH: Final[int] = 32


def cache_directory() -> Path:
    """Where scans are stored for this user.

    Returns:
        `$XDG_CACHE_HOME/miri-py/scans`, or `~/.cache/miri-py/scans`.
    """
    configured = os.environ.get(CACHE_HOME_VARIABLE, "").strip()
    home = Path(configured) if configured else Path.home() / ".cache"
    return home / CACHE_VENDOR / CACHE_SECTION


def cache_path(root: Path, fingerprint: tuple[int, float]) -> Path:
    """The file holding one package's scan at one fingerprint.

    The package path is hashed rather than used. A path is attacker
    influenced in the sense that matters here: it can be long, contain
    separators, or differ from another only in case, and none of that
    should decide a filename we create.

    Args:
        root: The installed package directory.
        fingerprint: Its module count and newest modification time.

    Returns:
        The file path. It is not created.
    """
    count, newest = fingerprint
    material = f"{root.resolve()}\x00{count}\x00{newest!r}".encode()
    digest = hashlib.sha256(material).hexdigest()[:DIGEST_LENGTH]
    return cache_directory() / f"{digest}{CACHE_SUFFIX}"


def disabled() -> bool:
    """Whether the caller has turned the cache off.

    Checked by BOTH halves. It guarded only reads at first, so a
    "disabled" cache still wrote a file on every scan, which is not
    what anyone setting that variable is asking for.

    Returns:
        True when the escape hatch is set to anything non-empty.
    """
    return bool(os.environ.get(DISABLE_VARIABLE, "").strip())


def read(path: Path) -> str:
    """The stored scan, as text.

    Args:
        path: The cache file.

    Returns:
        Its contents, or "" when there is nothing usable there. A
        missing file, an unreadable one and a truncated one are the
        same answer: parse instead.
    """
    if disabled():
        return ""
    try:
        return path.read_text(encoding="utf-8")
    except (OSError, ValueError, UnicodeDecodeError):
        return ""


def write(path: Path, payload: str) -> None:
    """Store one scan, replacing any file already at that path.

    Written to a neighbouring temporary file and renamed, so a reader
    arriving mid-write sees either the old scan or the new one and
    never half of one. A failure to store is not a failure to scan:
    a read-only home, a full disk and a sandbox all end here quietly.

    Args:
        path: The cache file.
        payload: The serialised scan.
    """
    if disabled():
        return
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        staging = path.with_name(f"{path.name}.{os.getpid()}")
        staging.write_text(payload, encoding="utf-8")
        staging.replace(path)
    except OSError:
        return
