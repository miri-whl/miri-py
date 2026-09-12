#!/usr/bin/env python3
"""Sync the vendored MIRI Standard check definitions from miri-whl/miri-standard.

This script is the ONLY writer of src/miri_py/linter/checks/data/. It fetches
the canonical check definitions (standards/python/checks/*.yaml) and their
schema (schemas/check-v2.json) at a pinned upstream commit, validates them, and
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
from typing import Any, Final, NamedTuple

import jsonschema
import yaml

UPSTREAM_REPO: Final[str] = "miri-whl/miri-standard"
UPSTREAM_CHECKS_PATH: Final[str] = "standards/python/checks"
# v2 since 0.5.0. The pairing is hard both ways: a v2 corpus fails
# against a vendored v1 and a v1 corpus fails against v2, because
# every definition declares its `$schema` and v2 requires it. That
# is the tripwire for a semantics change, and it fired on the first
# re-pin attempt — 57 definitions rejected, nothing written.
UPSTREAM_SCHEMA_PATH: Final[str] = "schemas/check-v2.json"

# What each family mirror calls its copy.
VENDORED_SCHEMA_NAME: Final[str] = "check-v2.json"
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
    # The Discovery Contract §4 envelope, schema-governed since 0.3.1 —
    # our MCP surface validates its own responses against it.
    "discovery-envelope-v1.json",
    # The Agent Integration Contract §3.2 event, new in 0.4.0. Vendored
    # so our binding's events are checked against the standard's own
    # rules rather than against our reading of them: the constraint that
    # `subject.package` is an import name is exactly what made
    # `dependency.add` unimplementable from a manifest edit, and we
    # found that by validating rather than by reading.
    "agent-event-v1.json",
)

# The upstream commit the vendored mirror is pinned to. Bump deliberately, review
# the diff, and re-run this script — never edit the vendored files by hand.
PINNED_SHA: Final[str] = "6f4493c38fc36557845c13a41d78567d5ee80d1f"

# Every family carries its own 100-point scale, so the weight invariant is
# per family and never global.
EXPECTED_TOTAL_WEIGHT: Final[int] = 100

REPO_ROOT: Final[Path] = Path(__file__).resolve().parent.parent
DATA_DIR: Final[Path] = REPO_ROOT / "src" / "miri_py" / "linter" / "checks" / "data"
SCHEMAS_DIR: Final[Path] = REPO_ROOT / "src" / "miri_py" / "schemas"
PROVENANCE_FILE: Final[Path] = DATA_DIR / "PROVENANCE.json"


class CheckFamily(NamedTuple):
    """One check family: a target, its upstream home, and its invariants.

    The standard defines four independent families, each scored on its own
    100-point scale. `python-wheel` vendors to the historical mirror root
    (`data/`) so nothing downstream moves; the rest vendor to
    `data/<target>/`.

    Attributes:
        target: The definitions' ``target`` value, and the data subdirectory.
        checks_path: Upstream directory holding the family's YAML files.
        id_prefix: Required prefix of every id in the family.
        expected_count: Number of active checks the family must have.
        version_doc: Upstream document carrying the family's
            ``*Specification Version:*`` stamp — the CURRENT version, never
            the per-check ``added_in`` (which is frozen history).
        subdir: Mirror subdirectory; empty for the historical root.
    """

    target: str
    checks_path: str
    id_prefix: str
    expected_count: int
    version_doc: str
    subdir: str

    @property
    def data_dir(self) -> Path:
        """The family's vendored mirror directory.

        Returns:
            ``data/`` for python-wheel, ``data/<target>/`` otherwise.
        """
        return DATA_DIR / self.subdir if self.subdir else DATA_DIR


CONSUMPTION_CHECKS: Final[str] = "standards/consumption/checks"

# Surface and consumer share one upstream directory and are split by id
# prefix, so a family is defined by its target, not by its path.
FAMILIES: Final[tuple[CheckFamily, ...]] = (
    CheckFamily(
        target="python-wheel",
        checks_path="standards/python/checks",
        id_prefix="MIRI-PY-",
        expected_count=40,
        version_doc="standards/python/linter-checklist.md",
        subdir="",
    ),
    CheckFamily(
        target="cli",
        checks_path="standards/cli/checks",
        id_prefix="MIRI-CLI-",
        expected_count=43,
        version_doc="standards/cli/linter-checklist.md",
        subdir="cli",
    ),
    CheckFamily(
        target="surface",
        checks_path=CONSUMPTION_CHECKS,
        id_prefix="MIRI-SURFACE-",
        expected_count=18,
        version_doc="standards/consumption/surface-conformance.md",
        subdir="surface",
    ),
    CheckFamily(
        target="consumer",
        checks_path=CONSUMPTION_CHECKS,
        id_prefix="MIRI-CONSUMER-",
        # 15 -> 17 at 0.4.0: MIRI-CONSUMER-050 (a trigger with nothing to
        # report answers absent, never empty) and -051 (trigger behavior is
        # independent of what the publisher ships). Both came from our
        # agent-integration proposal; 051 is the A13 attention attack.
        # 17 -> 18 at 0.5.0: MIRI-CONSUMER-052, no trust determination
        # survives a `package.replaced` event — a purl names a version,
        # not a byte stream, so reinstalling different bytes at the same
        # version moves nothing a consumer would compare.
        expected_count=18,
        version_doc="standards/consumption/consumer-conformance.md",
        subdir="consumer",
    ),
)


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


def fetch_check_files(checks_path: str, sha: str) -> dict[str, str]:
    """Fetch every check YAML in one upstream directory, keyed by filename.

    Args:
        checks_path: Upstream directory holding the YAML definitions.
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
                f"{checks_path}/",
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
        listing = gh_api(f"repos/{UPSTREAM_REPO}/contents/{checks_path}?ref={sha}")
        names = [entry["name"] for entry in listing if entry["name"].endswith(".yaml")]
    return {name: fetch_file(f"{checks_path}/{name}", sha) for name in names}


def validate(
    files: dict[str, str], schema: dict[str, Any], family: CheckFamily
) -> list[str]:
    """Validate one family's definitions; return a list of error strings.

    Args:
        files: The family's definition files, keyed by filename.
        schema: The parsed check-v1 schema.
        family: The family being validated (supplies its own invariants).

    Returns:
        Human-readable error strings; empty when the family is valid.
    """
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
        if not check_id.startswith(family.id_prefix):
            errors.append(f"{name}: unexpected id prefix for {family.target} target")
        if doc["target"] != family.target:
            errors.append(
                f"{name}: target {doc['target']!r} does not match "
                f"family {family.target!r}"
            )
        if doc["status"] == "active":
            active_ids.append(check_id)
            total_weight += doc["weight"]

    if len(active_ids) != family.expected_count:
        errors.append(
            f"{family.target}: expected {family.expected_count} active checks, "
            f"found {len(active_ids)}"
        )
    if len(set(active_ids)) != len(active_ids):
        errors.append("duplicate check ids found")
    if total_weight != EXPECTED_TOTAL_WEIGHT:
        errors.append(
            f"{family.target}: active weights sum to {total_weight}, "
            f"expected {EXPECTED_TOTAL_WEIGHT}"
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

# Where the standard declares its own release. The checklist carries a
# separate `*Specification Version*` — 0.2-draft while the standard is
# 0.4.0 — and the two were conflated because only the checklist's was
# recorded. A report that names one version must say which.
SITE_CONFIG_PATH: Final[str] = "website/site.yaml"
STANDARD_VERSION_UNKNOWN: Final[str] = "unknown"


def standard_version(site_config: str) -> str:
    """The MIRI Standard release the pinned commit belongs to.

    Args:
        site_config: Content of `website/site.yaml` at the pin.

    Returns:
        The declared version, or "unknown" when the file does not
        declare one — the sync must not fail over provenance metadata.
    """
    try:
        document = yaml.safe_load(site_config)
    except yaml.YAMLError:
        return STANDARD_VERSION_UNKNOWN
    if not isinstance(document, dict):
        return STANDARD_VERSION_UNKNOWN
    declared = document.get("version")
    return str(declared) if declared is not None else STANDARD_VERSION_UNKNOWN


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
    family: CheckFamily,
    files: dict[str, str],
    schema_text: str,
    sha: str,
    version_doc: str,
    standard: str,
) -> None:
    """Write one family's vendored mirror and its provenance record.

    Args:
        family: The family being written.
        files: Its definition files, keyed by filename.
        schema_text: The check-v2 schema text (vendored per family so each
            mirror verifies standalone).
        sha: The upstream commit synced at.
        version_doc: Content of the family's specification document.
        standard: The MIRI Standard release the pin belongs to.
    """
    data_dir = family.data_dir
    data_dir.mkdir(parents=True, exist_ok=True)
    for stale in data_dir.glob("MIRI-*.yaml"):
        stale.unlink()
    for name, content in files.items():
        (data_dir / name).write_text(content)
    (data_dir / VENDORED_SCHEMA_NAME).write_text(schema_text)
    provenance = {
        "upstream_repo": UPSTREAM_REPO,
        "upstream_path": family.checks_path,
        "target": family.target,
        "commit_sha": sha,
        "standard_version": standard,
        "checklist_version": checklist_version(files, version_doc),
        "synced_at": datetime.now(UTC).isoformat(timespec="seconds"),
        "content_sha256": content_hash(files, schema_text),
        "check_count": len(files),
    }
    (data_dir / "PROVENANCE.json").write_text(json.dumps(provenance, indent=2) + "\n")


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

    # Fetch each upstream directory once; families sharing a directory
    # (surface and consumer) split it by id prefix.
    directories: dict[str, dict[str, str]] = {}
    for family in FAMILIES:
        if family.checks_path not in directories:
            directories[family.checks_path] = fetch_check_files(
                family.checks_path, args.sha
            )

    per_family: dict[str, dict[str, str]] = {}
    errors: list[str] = []
    for family in FAMILIES:
        files = {
            name: content
            for name, content in directories[family.checks_path].items()
            if name.startswith(family.id_prefix)
        }
        per_family[family.target] = files
        errors.extend(validate(files, schema, family))

    if errors:
        print("Validation FAILED — nothing written:", file=sys.stderr)
        for error in errors:
            print(f"  - {error}", file=sys.stderr)
        return 1

    standard = standard_version(fetch_file(SITE_CONFIG_PATH, args.sha))
    for family in FAMILIES:
        files = per_family[family.target]
        version_doc = fetch_file(family.version_doc, args.sha)
        write_mirror(family, files, schema_text, args.sha, version_doc, standard)
        location = family.data_dir.relative_to(REPO_ROOT)
        print(f"  {family.target:<14} {len(files):>3} definitions -> {location}")

    for schema_name in UPSTREAM_SHARED_SCHEMAS:
        shared_schema = fetch_file(f"schemas/{schema_name}", args.sha)
        json.loads(shared_schema)  # must parse before we write it
        (SCHEMAS_DIR / schema_name).write_text(shared_schema)
    print(
        f"Vendored {len(UPSTREAM_SHARED_SCHEMAS)} shared schemas to "
        f"{SCHEMAS_DIR.relative_to(REPO_ROOT)}"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
