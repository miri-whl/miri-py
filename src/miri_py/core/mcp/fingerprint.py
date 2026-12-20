"""What a gated run reads, as one digest a confirm token binds.

A plan lists what a run would write or execute, and a token binds that
list. The list alone does not say what the run acts on: a wheel swapped
for one with the same files and different code has the same plan, and so
does a project whose sources were edited after it was planned. The plan
tool therefore digests the contents of every file the run reads (the
wheel and the releases it is compared with, or the project's tree), and
the gated tool digests them again and refuses the token when the two
differ.

Directories are walked without following symbolic links. A link counts
as its target's path, never the target's bytes, so the digest reads
nothing outside the folders it was given. Folders no run reads as input,
version control and virtualenvs and caches, are left out.
"""

from __future__ import annotations

import hashlib
import os
from collections.abc import Iterable, Iterator
from pathlib import Path
from typing import Final

#: Folders that are never a run's input, wherever they sit in the tree.
SKIPPED_DIRECTORIES: Final[frozenset[str]] = frozenset(
    {
        ".git",
        ".hg",
        ".svn",
        ".venv",
        "venv",
        "node_modules",
        "__pycache__",
        ".mypy_cache",
        ".pytest_cache",
        ".ruff_cache",
        ".tox",
        ".nox",
    }
)

#: What a digest records in place of a path's bytes.
MARK_FILE: Final[bytes] = b"file"
MARK_LINK: Final[bytes] = b"link"
MARK_MISSING: Final[bytes] = b"missing"
#: Read in pieces, so a large wheel is never held whole.
CHUNK_BYTES: Final[int] = 1 << 20


def _file_digest(path: Path) -> bytes:
    """The SHA-256 of one file's bytes.

    Args:
        path: A regular file.

    Returns:
        The digest.
    """
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(CHUNK_BYTES), b""):
            digest.update(chunk)
    return digest.digest()


def _entries(root: Path) -> Iterator[tuple[str, bytes, bytes]]:
    """Each path under `root`, in a fixed order, with what it holds.

    Args:
        root: A file, a directory, a link or a path that does not exist.

    Yields:
        (path relative to root, what kind of entry, its content digest or
        link target).
    """
    if root.is_symlink():
        yield "", MARK_LINK, os.readlink(root).encode()
        return
    if root.is_file():
        yield "", MARK_FILE, _file_digest(root)
        return
    if not root.is_dir():
        yield "", MARK_MISSING, b""
        return
    for folder, directories, files in os.walk(root):
        # In place, so the walk skips them; sorted, so the order is fixed.
        directories[:] = sorted(
            name for name in directories if name not in SKIPPED_DIRECTORIES
        )
        base = Path(folder)
        for name in sorted(files):
            path = base / name
            relative = path.relative_to(root).as_posix()
            if path.is_symlink():
                yield relative, MARK_LINK, os.readlink(path).encode()
            elif path.is_file():
                yield relative, MARK_FILE, _file_digest(path)
        for name in directories:
            path = base / name
            if path.is_symlink():
                # os.walk lists a linked folder and does not descend into it.
                yield (
                    path.relative_to(root).as_posix(),
                    MARK_LINK,
                    (os.readlink(path).encode()),
                )


def fingerprint(paths: Iterable[Path]) -> str:
    """One digest of every file under these paths, names and contents.

    Args:
        paths: What a run reads: files, and folders walked whole.

    Returns:
        The SHA-256, as hex. It changes when a file is added, removed,
        renamed or edited, or a link is pointed somewhere else.
    """
    digest = hashlib.sha256()
    for root in paths:
        digest.update(str(root).encode() + b"\0")
        for relative, kind, content in _entries(root):
            digest.update(relative.encode() + b"\0" + kind + b"\0" + content + b"\0")
    return digest.hexdigest()
