#!/usr/bin/env python3
"""Vendor the standard's MIRI-PY wheel fixture pack at the pinned commit.

This is the second fixture pack and it answers a different question from
the first. ``sync_fixtures.py`` vendors ``examples/fixtures`` — the
metadata a *consumer* reads, driving the CONSUMER and SURFACE families.
This one vendors ``examples/fixtures/python``: twelve arms built from one
package source, each carrying a defect the MIRI-PY checklist is supposed
to catch, plus the committee's expected findings for eleven of them.

The distinction matters because until now nothing tested what the
checklist says about a *wheel*. Our MIRI-PY implementation was verified
against wheels we wrote ourselves, which is the arrangement the standard
calls grading your own homework: a check and its test written by the same
hand agree by construction. These goldens were written by the committee
against arms we did not build, and several of them say explicitly which
wrong implementation they exist to catch.

Only the inputs are vendored — arm data, the shared package template, and
the expected findings. The wheels are built here by
``build_python_fixtures.py``, because a wheel is a build product and
committing one would pin a toolchain rather than a fixture.

Usage:
    poetry run python scripts/sync_python_fixtures.py --local-repo ../miri-standard
"""

from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Final

REPO_ROOT: Final[Path] = Path(__file__).resolve().parent.parent
FIXTURES_DIR: Final[Path] = REPO_ROOT / "tests" / "fixtures" / "python"
PROVENANCE_FILE: Final[Path] = FIXTURES_DIR / "PROVENANCE.json"

#: Where the pack lives upstream, and the three trees that are inputs.
#: `build` is a product and `build_python_fixtures.py` is reimplemented
#: here rather than vendored, the same division `sync_fixtures.py` makes.
UPSTREAM_PACK: Final[str] = "examples/fixtures/python"
VENDORED_SUBDIRS: Final[tuple[str, ...]] = ("data", "src", "expected")

#: What a file has to be to be vendored. The upstream tree carries a
#: README and a builder beside the data; neither is an input to ours.
VENDORED_SUFFIXES: Final[frozenset[str]] = frozenset({".json", ".py", ".md"})

_EXIT_OK: Final[int] = 0
_EXIT_FAILED: Final[int] = 1


def installed_commit() -> str:
    """The commit the installed checks package was built from.

    The pin is the installed package's rather than a constant here, so a
    resync cannot drift from the definitions the linter actually reads.

    Returns:
        The full 40-character commit sha, or empty when unavailable.
    """
    try:
        import miri_standard_checks
    except ImportError:  # pragma: no cover - install-time defect
        return ""
    sha = miri_standard_checks.manifest().get("checks_commit_sha", "")
    return str(sha)


def tracked_files(repo: Path, sha: str) -> list[str]:
    """Every path the upstream pack carries at one commit.

    Args:
        repo: The standard's checkout.
        sha: The commit to read.

    Returns:
        Repository-relative paths under the pack.
    """
    result = subprocess.run(
        ["git", "-C", str(repo), "ls-tree", "-r", "--name-only", sha, UPSTREAM_PACK],
        capture_output=True,
        text=True,
        check=True,
    )
    return [line for line in result.stdout.splitlines() if line]


def wanted(path: str) -> bool:
    """Whether one upstream path is an input this repository vendors.

    Args:
        path: A repository-relative path under the pack.

    Returns:
        True for the data, template and expected trees.
    """
    tail = path[len(UPSTREAM_PACK) + 1 :]
    if not any(tail.startswith(f"{sub}/") for sub in VENDORED_SUBDIRS):
        return False
    return Path(tail).suffix in VENDORED_SUFFIXES


def vendor(repo: Path, sha: str) -> int:
    """Copy the pack's inputs out of the checkout at one commit.

    Reads through ``git show`` rather than the working tree, so a dirty
    checkout cannot leak edits into what we pin. The upstream repository
    is never written to.

    Args:
        repo: The standard's checkout.
        sha: The commit to vendor at.

    Returns:
        How many files were written.
    """
    if FIXTURES_DIR.exists():
        shutil.rmtree(FIXTURES_DIR)
    written = 0
    for path in tracked_files(repo, sha):
        if not wanted(path):
            continue
        blob = subprocess.run(
            ["git", "-C", str(repo), "show", f"{sha}:{path}"],
            capture_output=True,
            check=True,
        ).stdout
        target = FIXTURES_DIR / path[len(UPSTREAM_PACK) + 1 :]
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(blob)
        written += 1
    return written


#: Recorded in PROVENANCE.json and recomputed by the goldens suite.
#: The commit alone could not detect a vendored file edited in place,
#: and the only integrity assertion was `len(commit_sha) == 40`, which
#: a row of zeroes satisfies.
PROVENANCE_BASENAME: Final[str] = "PROVENANCE.json"


def pack_digest(directory: Path) -> str:
    """A content hash over every vendored file.

    Deterministic and reproducible: paths are POSIX-relative to the pack
    root and sorted, and each contributes its path, a NUL, its byte
    length, a NUL, then its bytes — so a rename and an edit are both
    visible, and no concatenation of two files can impersonate a third.
    PROVENANCE.json itself is excluded, since it carries the result.

    Args:
        directory: The pack root.

    Returns:
        The hex digest.
    """
    digest = hashlib.sha256()
    files = sorted(
        path
        for path in directory.rglob("*")
        if path.is_file() and path.name != PROVENANCE_BASENAME
    )
    for path in files:
        payload = path.read_bytes()
        relative = path.relative_to(directory).as_posix()
        digest.update(relative.encode())
        digest.update(b"\0")
        digest.update(str(len(payload)).encode())
        digest.update(b"\0")
        digest.update(payload)
    return digest.hexdigest()


def main() -> int:
    """Vendor the pack and record what it was taken from.

    Returns:
        Process exit code.
    """
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--local-repo", required=True, type=Path)
    parser.add_argument(
        "--sha", default=None, help="upstream commit (default: the installed package's)"
    )
    args = parser.parse_args()

    sha = args.sha or installed_commit()
    if not sha:
        print("no commit to vendor at: pass --sha", file=sys.stderr)
        return _EXIT_FAILED
    if not (args.local_repo / ".git").exists():
        print(f"not a git checkout: {args.local_repo}", file=sys.stderr)
        return _EXIT_FAILED

    written = vendor(args.local_repo, sha)
    if not written:
        print(f"nothing vendored — is {UPSTREAM_PACK} present at {sha[:12]}?")
        return _EXIT_FAILED

    arms = sorted(p.name for p in (FIXTURES_DIR / "data").iterdir() if p.is_dir())
    goldens = sorted(p.name for p in (FIXTURES_DIR / "expected").glob("*.json"))
    PROVENANCE_FILE.write_text(
        json.dumps(
            {
                "source": f"miri-whl/miri-standard {UPSTREAM_PACK}",
                "commit_sha": sha,
                "content_sha256": pack_digest(FIXTURES_DIR),
                "arms": arms,
                "expected": goldens,
            },
            indent=2,
        )
        + "\n"
    )
    print(
        f"Vendored {written} files at {sha[:12]} -> {FIXTURES_DIR.relative_to(REPO_ROOT)}"
    )
    print(f"  {len(arms)} arm(s), {len(goldens)} golden(s)")
    return _EXIT_OK


if __name__ == "__main__":
    raise SystemExit(main())
