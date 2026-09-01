#!/usr/bin/env python3
"""Vendor the standard's consumption fixture pack for conformance tests.

The Surface and Consumer profiles are verified as *driven suites*: install
a fixture variant, issue a request, compare the envelope to a golden. The
fixtures are the standard's, not ours — inventing our own would let a
conformance claim drift from what the checks actually test.

CI has no clone of the upstream repository, so the pack is vendored here
under the same discipline as the check mirror: this script is its only
writer, and a provenance record pins the commit it came from.

Symlinks are preserved deliberately: the `symlinked` variant ships a
whitelisted document name that is a symlink out of the package, which is
the entire executable case for MIRI-SURFACE-021.

Usage:
    poetry run python scripts/sync_fixtures.py --local-repo ../miri-standard
"""

from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import subprocess
import sys
from datetime import UTC, datetime
from pathlib import Path
from typing import Final

REPO_ROOT: Final[Path] = Path(__file__).resolve().parent.parent
FIXTURES_DIR: Final[Path] = REPO_ROOT / "tests" / "fixtures" / "consumption"
PROVENANCE_FILE: Final[Path] = FIXTURES_DIR / "PROVENANCE.json"

UPSTREAM_REPO: Final[str] = "miri-whl/miri-standard"
UPSTREAM_FIXTURES: Final[str] = "examples/fixtures"

# What a driven suite needs: the metadata variants, the shared source
# template every variant is materialized from, and the goldens.
VENDORED_SUBDIRS: Final[tuple[str, ...]] = ("metadata", "src", "expected")


def _pinned_sha() -> str:
    """The commit the check mirror is pinned to.

    Fixtures and checks must come from ONE upstream commit: a fixture
    from a different revision than the check it exercises is how a suite
    silently tests the wrong thing.

    Returns:
        The pinned upstream SHA.
    """
    sys.path.insert(0, str(REPO_ROOT / "scripts"))
    from sync_checks import PINNED_SHA

    return PINNED_SHA


def _content_hash(root: Path) -> str:
    """Stable sha256 over the vendored tree.

    Args:
        root: The vendored fixtures directory.

    Returns:
        Hex digest over each file's relative path and bytes, sorted.
        Symlinks hash as their target text, not the file they point at.
    """
    digest = hashlib.sha256()
    for path in sorted(root.rglob("*"), key=lambda item: str(item)):
        if path.name == PROVENANCE_FILE.name or "__pycache__" in path.parts:
            continue
        relative = str(path.relative_to(root))
        if path.is_symlink():
            digest.update(f"{relative}\x00symlink\x00".encode())
            digest.update(str(path.readlink()).encode())
        elif path.is_file():
            digest.update(f"{relative}\x00file\x00".encode())
            digest.update(path.read_bytes())
    return digest.hexdigest()


def main() -> int:
    """Vendor the fixture pack at the pinned commit.

    Returns:
        Process exit code: 0 on success, 1 on failure.
    """
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--local-repo",
        type=Path,
        required=True,
        help="path to a local clone of the upstream repository",
    )
    parser.add_argument("--sha", default=None, help="upstream commit (default: pinned)")
    args = parser.parse_args()

    sha = args.sha or _pinned_sha()
    source_root = args.local_repo / UPSTREAM_FIXTURES
    if not source_root.is_dir():
        print(f"not found: {source_root}", file=sys.stderr)
        return 1

    # Read the tree at the pinned commit, not the working tree.
    committed = subprocess.run(
        ["git", "-C", str(args.local_repo), "ls-tree", "-r", "--name-only", sha],
        capture_output=True,
        text=True,
        check=True,
    ).stdout.splitlines()
    tracked = {
        line
        for line in committed
        if any(
            line.startswith(f"{UPSTREAM_FIXTURES}/{sub}/") for sub in VENDORED_SUBDIRS
        )
    }
    if not tracked:
        print(f"no fixture files tracked at {sha[:12]}", file=sys.stderr)
        return 1

    if FIXTURES_DIR.exists():
        shutil.rmtree(FIXTURES_DIR)
    FIXTURES_DIR.mkdir(parents=True)

    copied = 0
    for entry in sorted(tracked):
        relative = Path(entry).relative_to(UPSTREAM_FIXTURES)
        if "__pycache__" in relative.parts:
            continue
        source = source_root / relative
        destination = FIXTURES_DIR / relative
        destination.parent.mkdir(parents=True, exist_ok=True)
        # copy2 with follow_symlinks=False preserves the symlink itself,
        # which IS the MIRI-SURFACE-021 fixture.
        shutil.copy2(source, destination, follow_symlinks=False)
        copied += 1

    provenance = {
        "upstream_repo": UPSTREAM_REPO,
        "upstream_path": UPSTREAM_FIXTURES,
        "commit_sha": sha,
        "synced_at": datetime.now(UTC).isoformat(timespec="seconds"),
        "content_sha256": _content_hash(FIXTURES_DIR),
        "file_count": copied,
    }
    PROVENANCE_FILE.write_text(json.dumps(provenance, indent=2) + "\n")
    print(
        f"Vendored {copied} fixture files at {sha[:12]} -> "
        f"{FIXTURES_DIR.relative_to(REPO_ROOT)}"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
