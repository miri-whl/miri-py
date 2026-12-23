#!/usr/bin/env python3
"""Pin the MIRI Standard's checks package, and vendor its shared schemas.

The check definitions are read at run time from the installed
`miri_standard_checks` package; this script validates them, writes the
package's commit and content digest into the `standard` block of
src/miri_py/miri.yaml (the engine refuses any other package), and
writes the standard's shared schemas into src/miri_py/schemas/. It is
the only writer of both.

Prefer --wheel: the standard publishes `miri_standard_checks-<v>.whl` as a
data-only package carrying every definition and schema, with a manifest
naming the standard version, the commit it was built from, and a content
hash — and a SHA256SUMS beside it on the release. That file is immutable
and checkable; a commit is neither, since a branch can be force-pushed
out from under a pin. Reading the repository at a SHA reconstructs what
the wheel already is.

The --sha and --local-repo routes remain for syncing a commit that has
no release yet.

Usage:
    poetry run python scripts/sync_checks.py --wheel dist/miri_standard_checks-0.7.0-py3-none-any.whl
    poetry run python scripts/sync_checks.py --wheel <url> --sha256 <digest>
    poetry run python scripts/sync_checks.py            # sync at PINNED_SHA via GitHub
    poetry run python scripts/sync_checks.py --local-repo ../miri-standard
"""

from __future__ import annotations

import argparse
import base64
import hashlib
import json
import re
import shutil
import subprocess
import sys
import tempfile
import zipfile
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Final, NamedTuple
from urllib.parse import urlparse
from urllib.request import urlopen

import jsonschema
import yaml

UPSTREAM_REPO: Final[str] = "miri-whl/miri-standard"
UPSTREAM_CHECKS_PATH: Final[str] = "standards/python/checks"
# v2 since 0.5.0. The pairing is hard both ways: a v2 corpus fails
# against a vendored v1 and a v1 corpus fails against v2, because
# every definition declares its `$schema` and v2 requires it. That
# is the tripwire for a semantics change, and it fired on the first
# re-pin attempt — 57 definitions rejected, nothing written.
UPSTREAM_SCHEMA_PATH: Final[str] = "schemas/check-v3.json"

# What each family mirror calls its copy.
VENDORED_SCHEMA_NAME: Final[str] = "check-v3.json"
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
    # Read by the freshness checks whenever a previous release is
    # supplied. It was referenced in code and absent from this list, so
    # `miri score --previous-release` crashed on a missing file — the
    # flag had no test, so nothing exercised the path.
    "changelog-v1.json",
    # v1 is frozen and SUPERSEDED at 0.7.0; it is kept because a
    # consumer pinned to it is internally consistent rather than wrong,
    # and because the two files are the record of a rule change that
    # moves every tiered check's contribution.
    "scoring-v1.json",
    # The live scoring configuration since 0.7.0. It withdraws v1's
    # parked-in-T1 tier rule and replaces it with renormalization over
    # the tiers a check declares — the arithmetic this implementation
    # was already using, which v1 did not specify.
    "scoring-v2.json",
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
    # AGENT_EXAMPLES.json, schema-governed from 0.8.0 and late: four
    # active checks read the document (014, 015, 017 and 036) and it
    # had none, so two producers diverged without anything catching it.
    # The array shape specified upstream is the one this linter has
    # shipped in released wheels; `dependencies` is the field
    # MIRI-PY-015's second clause reads.
    "agent-examples-v1.json",
    # describe-v2, new in 0.10.0: the describe document for a command
    # line and an MCP server alike. It adds `open_world`, `uses_model`
    # and `error_codes` per command, which cli-describe-v1 closes out.
    # miri's own --describe validates against it from J4, and the cli
    # rules read those fields to decide what may run bare.
    "describe-v2.json",
)

# The upstream commit the vendored mirror is pinned to. Bump deliberately, review
# the diff, and re-run this script — never edit the vendored files by hand.
# 0.7.0, the commit the published `miri_standard_checks-0.7.0` wheel
# declares in its own manifest. Verified against that wheel with
# --verify-wheel: the mirror this writes is byte-identical to the
# artifact the standard ships, so the pin is not a claim about a commit
# but a checkable statement about a released file.
# 0.7.1. The wheel's manifest names this too and wins when --wheel is
# given; this is the fallback for the repository routes, and for
# sync_fixtures.py, which imports it. Full sha, not abbreviated: the
# fixtures mirror records whatever it is handed, and a short one there
# against a full one in the checks mirror fails the pins-agree guard.
PINNED_SHA: Final[str] = "8dadecc139b4033aa61bb3666a6f0b85ce2f5579"

# Every family carries its own 100-point scale, so the weight invariant is
# per family and never global.
EXPECTED_TOTAL_WEIGHT: Final[int] = 100

REPO_ROOT: Final[Path] = Path(__file__).resolve().parent.parent
DATA_DIR: Final[Path] = (
    REPO_ROOT / "src" / "miri_py" / "features" / "score" / "engine" / "data"
)
SCHEMAS_DIR: Final[Path] = REPO_ROOT / "src" / "miri_py" / "schemas"
# The product wiring whose `standard` block pins the checks package.
MIRI_CONFIG: Final[Path] = REPO_ROOT / "src" / "miri_py" / "miri.yaml"
# The manifest fields the pin copies, each one line of that block.
PIN_FIELDS: Final[tuple[str, ...]] = ("checks_commit_sha", "content_sha256")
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
        expected_count=43,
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


#: Set by --wheel: the released checks package, opened once.
WHEEL: zipfile.ZipFile | None = None
#: Where the wheel keeps what the repository keeps under other names.
WHEEL_ROOT: Final[str] = "miri_standard_checks"
WHEEL_MANIFEST: Final[str] = f"{WHEEL_ROOT}/manifest.json"
#: Repository checks directory -> the wheel's family directory.
WHEEL_FAMILY_DIRS: Final[dict[str, str]] = {
    "standards/python/checks": "python",
    "standards/cli/checks": "cli",
    "standards/consumption/checks": "consumption",
}


def resolve_wheel(location: str, expected_sha256: str | None) -> Path:
    """The wheel to sync from, downloaded if remote and checked if asked.

    A released wheel is only better than a commit pin if its identity is
    actually verified, so the digest published in the release's
    SHA256SUMS is checked here rather than trusted. Without --sha256 the
    file is used as given and the omission is said out loud: an
    unverified download is a worse pin than the commit it replaces.

    Args:
        location: A local path, or an https URL to fetch.
        expected_sha256: The digest from SHA256SUMS, when supplied.

    Returns:
        Path to the wheel on disk.

    Raises:
        SystemExit: When the file is missing, or its digest disagrees.
    """
    parsed = urlparse(location)
    if parsed.scheme:
        # https only, checked rather than assumed: urlopen honours file:
        # and ftp: too, and this function's whole claim is that what it
        # returns came from the release it names.
        if parsed.scheme != "https":
            raise SystemExit(
                f"refusing to fetch a wheel over {parsed.scheme!r}: https only"
            )
        target = Path(tempfile.gettempdir()) / Path(parsed.path).name
        print(f"Downloading {location} ...")
        with urlopen(location) as response, target.open("wb") as handle:  # noqa: S310
            shutil.copyfileobj(response, handle)
    else:
        target = Path(location)
    if not target.is_file():
        raise SystemExit(f"wheel not found: {target}")

    digest = hashlib.sha256(target.read_bytes()).hexdigest()
    if expected_sha256 is None:
        print(f"  sha256 {digest} (unverified — pass --sha256 from SHA256SUMS)")
    elif digest != expected_sha256:
        raise SystemExit(
            f"wheel digest mismatch:\n  expected {expected_sha256}\n  got      {digest}"
        )
    else:
        print(f"  sha256 {digest} verified against SHA256SUMS")
    return target


def write_pin(manifest: dict[str, Any]) -> None:
    """Write the wheel's commit and content digest into miri.yaml.

    Only the two values change, so the block's comments stay. The engine
    compares the installed package's manifest with them before it loads
    a check, so a manifest rewritten after install is refused.

    Args:
        manifest: The released wheel's manifest.

    Raises:
        SystemExit: When the block does not hold exactly one line per field.
    """
    text = MIRI_CONFIG.read_text()
    for name in PIN_FIELDS:
        line = re.compile(rf"^(  {name}: )\S+$", re.MULTILINE)
        # A commit and a digest are hex, so the value is safe as a template.
        text, count = line.subn(rf"\g<1>{manifest[name]}", text)
        if count != 1:
            raise SystemExit(
                f"{MIRI_CONFIG}: expected one `{name}:` line in its standard "
                f"block, found {count}; nothing was pinned"
            )
    MIRI_CONFIG.write_text(text)


def wheel_manifest() -> dict[str, Any]:
    """The released wheel's own account of what it carries.

    Returns:
        The manifest: standard version, the commit it was built from,
        and the content hash covering every other file in it.

    Raises:
        SystemExit: When --wheel was not given.
    """
    if WHEEL is None:
        raise SystemExit("wheel_manifest() called without --wheel")
    return json.loads(WHEEL.read(WHEEL_MANIFEST))


def wheel_path_for(path: str) -> str:
    """The wheel member holding what `path` names in the repository.

    Args:
        path: A repository-relative path, as the family table spells it.

    Returns:
        The member name inside the wheel.

    Raises:
        KeyError: When the wheel does not carry that kind of file. The
            checklist documents are the known case — the wheel ships
            definitions and schemas, not the prose around them.
    """
    if path.startswith("schemas/"):
        return f"{WHEEL_ROOT}/{path}"
    family = WHEEL_FAMILY_DIRS.get(path.rstrip("/"))
    if family is None:
        raise KeyError(path)
    return f"{WHEEL_ROOT}/checks/{family}"


def fetch_file(path: str, sha: str) -> str:
    """Fetch one file's content from the upstream repo at the given commit.

    Args:
        path: Repository-relative file path.
        sha: The upstream commit to read at.

    Returns:
        The file content.
    """
    if WHEEL is not None:
        return WHEEL.read(wheel_path_for(path)).decode("utf-8")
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
    if WHEEL is not None:
        prefix = f"{wheel_path_for(checks_path)}/"
        return {
            name[len(prefix) :]: WHEEL.read(name).decode("utf-8")
            for name in sorted(WHEEL.namelist())
            if name.startswith(prefix) and name.endswith(".yaml")
        }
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


def wheel_checklist_version(family: CheckFamily) -> str | None:
    """The checklist version the wheel declares for one family.

    Absent before 0.7.1: the manifest carried no per-family block, so a
    wheel-sourced sync had to carry the previous mirror's value forward
    and a wheel-only consumer could not report the field at all. We
    raised that; 0.7.1 added `families`, keyed by id prefix without its
    trailing dash, with a different revision for each of the four —
    which is why one top-level field would have been wrong for three.

    Args:
        family: The family to look up.

    Returns:
        The declared version, or None on a wheel that predates the
        block, leaving the caller to carry forward.
    """
    families = wheel_manifest().get("families")
    if not isinstance(families, dict):
        return None
    block = families.get(family.id_prefix.rstrip("-"))
    if not isinstance(block, dict):
        return None
    declared = block.get("checklist_version")
    return str(declared) if declared else None


def vendored_checklist_version(family: CheckFamily) -> str:
    """The checklist version the existing mirror already records.

    The fallback for a wheel that predates the manifest's `families`
    block. Falling back to the newest `added_in` would answer a
    different question — those are frozen history, so it reports
    0.6.0-draft where the checklist says 0.3-draft — and inventing a
    value is worse than carrying the last verified one forward.

    Args:
        family: The family whose mirror to read.

    Returns:
        The recorded checklist version, or the unknown marker when
        there is no mirror yet.
    """
    record = family.data_dir / "PROVENANCE.json"
    if not record.exists():
        return STANDARD_VERSION_UNKNOWN
    return str(
        json.loads(record.read_text()).get(
            "checklist_version", STANDARD_VERSION_UNKNOWN
        )
    )


def write_mirror(
    family: CheckFamily,
    files: dict[str, str],
    schema_text: str,
    sha: str,
    checklist: str,
    standard: str,
) -> None:
    """Write one family's vendored mirror and its provenance record.

    Args:
        family: The family being written.
        files: Its definition files, keyed by filename.
        schema_text: The check-v2 schema text (vendored per family so each
            mirror verifies standalone).
        sha: The upstream commit synced at.
        checklist: The family's checklist version, already resolved —
            from its specification document when syncing a repository,
            and carried forward from the existing mirror when syncing a
            wheel, which ships definitions and schemas but not the prose
            around them.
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
        "checklist_version": checklist,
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
    parser.add_argument(
        "--wheel",
        default=None,
        help="the released miri_standard_checks wheel to sync FROM — a "
        "local path or an https URL. Preferred: it is immutable and its "
        "manifest names the standard version, the commit, and a content "
        "hash, where a commit pin trusts a branch not to move.",
    )
    parser.add_argument(
        "--sha256",
        default=None,
        help="expected sha256 of --wheel, as published in the release's "
        "SHA256SUMS. Refuses to sync from a wheel that does not match.",
    )
    args = parser.parse_args()

    global LOCAL_REPO, WHEEL
    LOCAL_REPO = args.local_repo

    sha = args.sha
    if args.wheel:
        archive_path = resolve_wheel(args.wheel, args.sha256)
        WHEEL = zipfile.ZipFile(archive_path)
        manifest = wheel_manifest()
        # The wheel says which commit it was built from, so the pin is
        # read off the artifact rather than asserted alongside it.
        sha = str(manifest["checks_commit_sha"])
        print(
            f"Syncing from {archive_path.name}: standard "
            f"{manifest['standard_version']}, built at {sha[:12]}"
        )
        if sha != args.sha:
            print(
                f"  note: PINNED_SHA is {args.sha[:12]}; the wheel's own "
                f"commit {sha[:12]} wins"
            )
    else:
        source = f"local clone {args.local_repo}" if args.local_repo else "GitHub API"
        print(f"Syncing {UPSTREAM_REPO}@{sha[:12]} via {source} ...")
    schema_text = fetch_file(UPSTREAM_SCHEMA_PATH, sha)
    schema = json.loads(schema_text)

    # Fetch each upstream directory once; families sharing a directory
    # (surface and consumer) split it by id prefix.
    directories: dict[str, dict[str, str]] = {}
    for family in FAMILIES:
        if family.checks_path not in directories:
            directories[family.checks_path] = fetch_check_files(family.checks_path, sha)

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

    if WHEEL is not None:
        standard = str(wheel_manifest()["standard_version"])
    else:
        standard = standard_version(fetch_file(SITE_CONFIG_PATH, sha))

    # Definitions are NOT written here any more. They are the standard's
    # and are read from its installed package at run time, so vendoring
    # a second copy would create the drift this script existed to
    # prevent. What is validated above still matters: it proves the
    # artifact this repository pins is internally coherent before its
    # schemas are taken from it. The old mirror is under archive/.
    for family in FAMILIES:
        print(f"  {family.target:<14} {len(per_family[family.target]):>3} validated")
    print(f"  standard {standard} at {sha[:12]} — definitions read from the package")
    if WHEEL is not None:
        write_pin(wheel_manifest())
        print(f"Pinned the checks package in {MIRI_CONFIG.relative_to(REPO_ROOT)}")
    else:
        print(
            "  the pin in miri.yaml is unchanged: only a released wheel carries the digest"
        )

    for schema_name in UPSTREAM_SHARED_SCHEMAS:
        shared_schema = fetch_file(f"schemas/{schema_name}", sha)
        json.loads(shared_schema)  # must parse before we write it
        (SCHEMAS_DIR / schema_name).write_text(shared_schema)
    print(
        f"Vendored {len(UPSTREAM_SHARED_SCHEMAS)} shared schemas to "
        f"{SCHEMAS_DIR.relative_to(REPO_ROOT)}"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
