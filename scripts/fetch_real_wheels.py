"""Fetch the pinned real-wheel corpus.

The wheels are not committed: botocore alone is 16 MB. They are pinned
by URL and SHA-256 in `tests/fixtures/real_wheels/MANIFEST.json` and
fetched here, the same way `make sync-checks` pins the standard's own
release wheel rather than vendoring a copy that could drift.

A file whose digest does not match the manifest is deleted and the run
fails. These are third-party artifacts: nothing here executes them, and
the corpus test reads them as archives only.

Usage:
    poetry run python scripts/fetch_real_wheels.py [--dest DIR]
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
import urllib.request
from pathlib import Path
from typing import Final

PROJECT_ROOT: Final[Path] = Path(__file__).resolve().parents[1]
MANIFEST: Final[Path] = (
    PROJECT_ROOT / "tests" / "fixtures" / "real_wheels" / "MANIFEST.json"
)
DEFAULT_DEST: Final[Path] = PROJECT_ROOT / ".tmp" / "real-wheels"
CHUNK: Final[int] = 1 << 16
#: The only scheme this script will open.
HTTPS_PREFIX: Final[str] = "https://"


def _digest(path: Path) -> str:
    """The file's SHA-256, read in chunks.

    Args:
        path: The file to hash.

    Returns:
        Lowercase hex digest.
    """
    sha = hashlib.sha256()
    with path.open("rb") as handle:
        while chunk := handle.read(CHUNK):
            sha.update(chunk)
    return sha.hexdigest()


def fetch(dest: Path) -> int:
    """Download every manifest entry into `dest`, verifying each.

    Args:
        dest: Where the wheels land.

    Returns:
        Process exit status: 0 when every wheel is present and verified.
    """
    document = json.loads(MANIFEST.read_text(encoding="utf-8"))
    dest.mkdir(parents=True, exist_ok=True)
    failures: list[str] = []

    for entry in document["wheels"]:
        target = dest / entry["filename"]
        if target.exists() and _digest(target) == entry["sha256"]:
            print(f"  have  {entry['filename']}")
            continue
        print(f"  fetch {entry['filename']} ({entry['size']} bytes)")
        # The scheme is checked before opening. The URL comes from a
        # file in the repository, which makes it trusted input and not
        # verified input: an edit introducing `file:` or a custom scheme
        # would have this script read whatever it named, and the digest
        # check downstream cannot help because the attacker editing the
        # URL can edit the digest beside it.
        if not entry["url"].startswith(HTTPS_PREFIX):
            failures.append(f"{entry['filename']}: url is not {HTTPS_PREFIX}")
            continue
        try:
            with urllib.request.urlopen(entry["url"]) as response:  # noqa: S310
                target.write_bytes(response.read())
        except OSError as error:
            failures.append(f"{entry['filename']}: {error}")
            continue
        actual = _digest(target)
        if actual != entry["sha256"]:
            # Deleted rather than left on disk: a wheel that is not the
            # one we pinned must not be scored, and a half-verified
            # corpus is worse than an absent one.
            target.unlink(missing_ok=True)
            failures.append(
                f"{entry['filename']}: sha256 {actual} is not the pinned "
                f"{entry['sha256']}"
            )

    if failures:
        print("\nfailed:", file=sys.stderr)
        for failure in failures:
            print(f"  {failure}", file=sys.stderr)
        return 1
    print(f"\n{len(document['wheels'])} wheels verified in {dest}")
    return 0


def main() -> int:
    """Parse arguments and fetch.

    Returns:
        Process exit status.
    """
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dest", type=Path, default=DEFAULT_DEST)
    return fetch(parser.parse_args().dest)


if __name__ == "__main__":
    raise SystemExit(main())
