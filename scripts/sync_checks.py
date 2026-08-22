#!/usr/bin/env python3
"""Sync the vendored MIRI Standard check definitions from miri-whl/miri-standard.

This script is the ONLY writer of src/miri_py/linter/checks/data/. It fetches
the canonical check definitions (standards/python/checks/*.yaml) and their
schema (schemas/check-v1.json) at a pinned upstream commit, validates them, and
writes them verbatim alongside a provenance record.

Requires the `gh` CLI (authenticated) for repository access, or a local
clone of the upstream repository via --local-repo (files are read with
`git show <sha>:<path>`, so the working tree state is irrelevant).

Usage:
    poetry run python scripts/sync_checks.py            # sync at PINNED_SHA
    poetry run python scripts/sync_checks.py --sha ...  # sync at another commit
    poetry run python scripts/sync_checks.py --local-repo ../miri-standard
"""

from __future__ import annotations

import argparse
import base64
import hashlib
import json
import re
import subprocess
import sys
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Final

import jsonschema
import yaml

UPSTREAM_REPO: Final[str] = "miri-whl/miri-standard"
UPSTREAM_CHECKS_PATH: Final[str] = "standards/python/checks"
UPSTREAM_SCHEMA_PATH: Final[str] = "schemas/check-v1.json"
# Shared wire-format schemas vendored verbatim into miri_py.schemas so the
# generator, linter, and CLI validate against exactly what the standard
# publishes. Same no-local-edits rule as the check mirror.
UPSTREAM_SHARED_SCHEMAS: Final[tuple[str, ...]] = (
    "lifecycle-v1.json",
    "sdk-manifest-v1.json",
    "migration-guide-v1.json",
    "usage-patterns-v1.json",
    "api-graph-v1.json",
    "cli-describe-v1.json",
    "lint-report-v1.json",
    "scoring-v1.json",
)

# The upstream commit the vendored mirror is pinned to. Bump deliberately, review
# the diff, and re-run this script — never edit the vendored files by hand.
PINNED_SHA: Final[str] = "607f339d3d9d80c3bd3d728fede25f9d37dd5fe8"

EXPECTED_ACTIVE_CHECKS: Final[int] = 40
EXPECTED_TOTAL_WEIGHT: Final[int] = 100
CHECK_ID_PREFIX: Final[str] = "MIRI-PY-"

REPO_ROOT: Final[Path] = Path(__file__).resolve().parent.parent
DATA_DIR: Final[Path] = REPO_ROOT / "src" / "miri_py" / "linter" / "checks" / "data"
SCHEMAS_DIR: Final[Path] = REPO_ROOT / "src" / "miri_py" / "schemas"
PROVENANCE_FILE: Final[Path] = DATA_DIR / "PROVENANCE.json"


# Set by main() when --local-repo is given; None means fetch via gh.
LOCAL_REPO: Path | None = None


def gh_api(endpoint: str) -> Any:
    """Call the GitHub API via the authenticated gh CLI.

    Args:
        endpoint: The API endpoint path.

    Returns:
        The decoded JSON response.
    """
    result = subprocess.run(
        ["gh", "api", endpoint],
        capture_output=True,
        text=True,
        check=True,
    )
    return json.loads(result.stdout)


def fetch_file(path: str, sha: str) -> str:
    """Fetch one file's content from the upstream repo at the given commit.

    Args:
        path: Repository-relative file path.
        sha: The upstream commit to read at.

    Returns:
        The file content.
    """
    if LOCAL_REPO is not None:
        result = subprocess.run(
            ["git", "-C", str(LOCAL_REPO), "show", f"{sha}:{path}"],
            capture_output=True,
            text=True,
            check=True,
        )
        return result.stdout
    payload = gh_api(f"repos/{UPSTREAM_REPO}/contents/{path}?ref={sha}")
    return base64.b64decode(payload["content"]).decode("utf-8")


def fetch_check_files(sha: str) -> dict[str, str]:
    """Fetch every check YAML at the given commit, keyed by filename.

    Args:
        sha: The upstream commit to read at.

    Returns:
        Mapping of definition filename to file content.
    """
    if LOCAL_REPO is not None:
        listing_output = subprocess.run(
            [
                "git",
                "-C",
                str(LOCAL_REPO),
                "ls-tree",
                "--name-only",
                sha,
                f"{UPSTREAM_CHECKS_PATH}/",
            ],
            capture_output=True,
            text=True,
            check=True,
        ).stdout
        names = [
            Path(line).name
            for line in listing_output.splitlines()
            if line.endswith(".yaml")
        ]
    else:
        listing = gh_api(
            f"repos/{UPSTREAM_REPO}/contents/{UPSTREAM_CHECKS_PATH}?ref={sha}"
        )
        names = [entry["name"] for entry in listing if entry["name"].endswith(".yaml")]
    return {name: fetch_file(f"{UPSTREAM_CHECKS_PATH}/{name}", sha) for name in names}


def validate(files: dict[str, str], schema: dict[str, Any]) -> list[str]:
    """Validate the fetched definitions; return a list of error strings."""
    errors: list[str] = []
    active_ids: list[str] = []
    total_weight = 0

    for name, content in sorted(files.items()):
        try:
            doc = yaml.safe_load(content)
        except yaml.YAMLError as exc:
            errors.append(f"{name}: YAML parse error: {exc}")
            continue
        try:
            jsonschema.validate(doc, schema)
        except jsonschema.ValidationError as exc:
            errors.append(f"{name}: schema violation: {exc.message}")
            continue
        check_id = doc["id"]
        if f"{check_id}.yaml" != name:
            errors.append(f"{name}: filename does not match id {check_id}")
        if not check_id.startswith(CHECK_ID_PREFIX):
            errors.append(f"{name}: unexpected id prefix for python target")
        if doc["status"] == "active":
            active_ids.append(check_id)
            total_weight += doc["weight"]

    if len(active_ids) != EXPECTED_ACTIVE_CHECKS:
        errors.append(
            f"expected {EXPECTED_ACTIVE_CHECKS} active checks, found {len(active_ids)}"
        )
    if len(set(active_ids)) != len(active_ids):
        errors.append("duplicate check ids found")
    if total_weight != EXPECTED_TOTAL_WEIGHT:
        errors.append(
            f"active check weights sum to {total_weight}, expected {EXPECTED_TOTAL_WEIGHT}"
        )
    return errors


def content_hash(files: dict[str, str], schema_text: str) -> str:
    """Stable sha256 over the schema and all check files, sorted by name."""
    digest = hashlib.sha256()
    digest.update(schema_text.encode("utf-8"))
    for name in sorted(files):
        digest.update(name.encode("utf-8"))
        digest.update(files[name].encode("utf-8"))
    return digest.hexdigest()


CHECKLIST_DOC_PATH: Final[str] = "standards/python/linter-checklist.md"
_SPEC_VERSION_PATTERN: Final = re.compile(r"\*Specification Version:\s*([\w.+-]+)\*")


def checklist_version(files: dict[str, str], checklist_doc: str) -> str:
    """The standard's CURRENT checklist version.

    Read from the checklist document's ``*Specification Version: ...*``
    stamp — the per-check ``added_in`` fields are historical records of
    when each check entered the standard and stay at their original
    values across version bumps (they must never drive the reported
    version). Falls back to the newest ``added_in`` when the stamp is
    absent.

    Args:
        files: Mapping of definition filename to YAML content.
        checklist_doc: The linter-checklist.md content at the pin.

    Returns:
        The version string (e.g. ``0.2-draft``).
    """
    match = _SPEC_VERSION_PATTERN.search(checklist_doc)
    if match:
        return match.group(1)
    versions = {yaml.safe_load(content)["added_in"] for content in files.values()}
    return max(versions)


def write_mirror(
    files: dict[str, str], schema_text: str, sha: str, checklist_doc: str
) -> None:
    """Write the vendored mirror and its provenance record."""
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    for stale in DATA_DIR.glob("MIRI-*.yaml"):
        stale.unlink()
    for name, content in files.items():
        (DATA_DIR / name).write_text(content)
    (DATA_DIR / "check-v1.json").write_text(schema_text)
    provenance = {
        "upstream_repo": UPSTREAM_REPO,
        "upstream_path": UPSTREAM_CHECKS_PATH,
        "commit_sha": sha,
        "checklist_version": checklist_version(files, checklist_doc),
        "synced_at": datetime.now(UTC).isoformat(timespec="seconds"),
        "content_sha256": content_hash(files, schema_text),
        "check_count": len(files),
    }
    PROVENANCE_FILE.write_text(json.dumps(provenance, indent=2) + "\n")


def main() -> int:
    """Run the sync.

    Returns:
        Process exit code: 0 on success, 1 on validation failure.
    """
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sha", default=PINNED_SHA, help="upstream commit to sync at")
    parser.add_argument(
        "--local-repo",
        type=Path,
        default=None,
        help="path to a local clone of the upstream repo; files are read "
        "with `git show` at --sha instead of the GitHub API",
    )
    args = parser.parse_args()

    global LOCAL_REPO
    LOCAL_REPO = args.local_repo

    source = f"local clone {args.local_repo}" if args.local_repo else "GitHub API"
    print(f"Syncing {UPSTREAM_REPO}@{args.sha[:12]} via {source} ...")
    schema_text = fetch_file(UPSTREAM_SCHEMA_PATH, args.sha)
    schema = json.loads(schema_text)
    files = fetch_check_files(args.sha)
    print(f"Fetched {len(files)} check definitions + check-v1.json")

    errors = validate(files, schema)
    if errors:
        print("Validation FAILED — nothing written:", file=sys.stderr)
        for error in errors:
            print(f"  - {error}", file=sys.stderr)
        return 1

    checklist_doc = fetch_file(CHECKLIST_DOC_PATH, args.sha)
    write_mirror(files, schema_text, args.sha, checklist_doc)
    for schema_name in UPSTREAM_SHARED_SCHEMAS:
        shared_schema = fetch_file(f"schemas/{schema_name}", args.sha)
        json.loads(shared_schema)  # must parse before we write it
        (SCHEMAS_DIR / schema_name).write_text(shared_schema)
    print(f"Wrote {len(files)} definitions to {DATA_DIR.relative_to(REPO_ROOT)}")
    print(
        f"Vendored {len(UPSTREAM_SHARED_SCHEMAS)} shared schemas to "
        f"{SCHEMAS_DIR.relative_to(REPO_ROOT)}"
    )
    print(f"Provenance: {PROVENANCE_FILE.relative_to(REPO_ROOT)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
