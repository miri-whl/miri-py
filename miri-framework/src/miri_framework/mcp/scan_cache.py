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

import contextlib
import hashlib
import os
from functools import lru_cache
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
#: Every module beside this one is part of the cache key, so upgrading
#: miri invalidates every stored scan.
#:
#: Keying on the package fingerprint alone was wrong in the way that
#: matters most: a scan is miri's reading of a package, not the
#: package. 0.10.1 changed how `*args` is rendered, and a 0.10.0 scan
#: of unchanged source was served in preference to re-reading it.
#:
#: That was first fixed with a LIST of the four modules that built a
#: scan. Two more arrived the same release, `imports.py` and
#: `inheritance.py`, and nobody updated the list, so a change to
#: either was served from cache: the original defect wearing a
#: different file name (reported as X3). A list of what matters has to
#: be maintained by whoever changes what matters, and the directory
#: already knows.
PRODUCER_SUFFIX: Final[str] = ".py"
#: How many stored scans survive a write. A scan is megabytes, and a
#: session reads a handful of packages.
MAX_STORED_SCANS: Final[int] = 8


@lru_cache(maxsize=1)
def producer_digest() -> str:
    """A digest of the code that builds a scan.

    Read from disk rather than imported: `source.py` imports this
    module, so importing it back would be circular. Cached for the
    process, because the files cannot change under a running
    interpreter in any way that should be honoured.

    Returns:
        A short hex digest, or "" when the modules cannot be read, in
        which case the caller treats the cache as unusable rather than
        risking a stale answer.
    """
    return modules_digest(Path(__file__).parent)


def modules_digest(folder: Path) -> str:
    """A digest of every module in one folder, by name and content.

    Split from `producer_digest` so a test can prove that a change to
    any module changes the key on a copy of the folder. The test used to
    append to miri's own source files and restore them, which a
    parallel test run reads mid-edit.

    Args:
        folder: The folder whose modules make up the key.

    Returns:
        A short hex digest, or "" when a module cannot be read.
    """
    digest = hashlib.sha256()
    for module in sorted(folder.glob(f"*{PRODUCER_SUFFIX}")):
        try:
            digest.update(module.name.encode())
            digest.update(module.read_bytes())
        except OSError:
            return ""
    return digest.hexdigest()[:DIGEST_LENGTH]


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
    material = (
        f"{root.resolve()}\x00{count}\x00{newest!r}\x00{producer_digest()}".encode()
    )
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
    if disabled() or not producer_digest():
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
    _evict(path)


def _evict(keep: Path) -> None:
    """Remove stored scans this directory no longer needs.

    Every reinstall, new virtualenv and edit to an editable install
    produces a new key, and nothing removed the old file. One SDK's
    scan is 13MB, so a machine querying an editable install after each
    edit grew by that much per edit; a reporter's cache reached 47
    files and 18MB in a day (reported as W6).

    Kept to a small number of recent files rather than one. A machine
    reading several packages, or the same package from two
    virtualenvs, should not make each run evict the other's work.

    Args:
        keep: The file just written, which is never removed.
    """
    try:
        stored = sorted(
            keep.parent.glob(f"*{CACHE_SUFFIX}"),
            key=lambda entry: entry.stat().st_mtime,
            reverse=True,
        )
    except OSError:
        return
    for stale in stored[MAX_STORED_SCANS:]:
        if stale == keep:
            continue
        with contextlib.suppress(OSError):
            stale.unlink()
