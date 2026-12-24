"""The shipped rules' layout, checked file by file.

One rule per file, the file named for the rule's id, `manifest.json` in step
with the files, and a test file per rule. The rule set is empty until step
H1, so `test_package.py` also feeds these checks bad fixtures, to show they
fail when they should.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Final

import yaml

RULE_SUFFIX: Final[str] = ".yml"
TEST_SUFFIX: Final[str] = "-test.yml"


def _rule_documents(path: Path) -> list[object]:
    """Read every YAML document in a rule file.

    Args:
        path: The rule file.

    Returns:
        Its documents, empty ones left out.
    """
    with path.open(encoding="utf-8") as handle:
        return [doc for doc in yaml.safe_load_all(handle) if doc is not None]


def _manifest(path: Path) -> dict[str, dict[str, object]]:
    """Read the manifest's entries by id.

    Args:
        path: `manifest.json`.

    Returns:
        Each entry, by id.
    """
    document = json.loads(path.read_text(encoding="utf-8"))
    return {str(entry["id"]): entry for entry in document["rules"]}


def rule_problems(rules_dir: Path, manifest: Path, tests_dir: Path) -> list[str]:
    """Find every way the rules break the package's layout.

    Args:
        rules_dir: The shipped rules folder.
        manifest: `manifest.json`.
        tests_dir: The rule tests folder.

    Returns:
        One message per problem; empty when the layout holds.
    """
    problems: list[str] = []
    rule_files = sorted(rules_dir.glob("*.y*ml"))
    entries = _manifest(manifest)
    for path in rule_files:
        if path.suffix != RULE_SUFFIX:
            problems.append(f"{path.name}: use the {RULE_SUFFIX} suffix")
        documents = _rule_documents(path)
        if len(documents) != 1 or not isinstance(documents[0], dict):
            problems.append(f"{path.name}: holds {len(documents)} rules, not 1")
            continue
        rule = documents[0]
        if rule.get("id") != path.stem:
            problems.append(f"{path.name}: its id is {rule.get('id')}")
        entry = entries.get(path.stem)
        if entry is None:
            problems.append(f"{path.stem}: not in the manifest")
            continue
        metadata = rule.get("metadata") or {}
        if entry.get("revision") != metadata.get("revision"):
            problems.append(f"{path.stem}: the manifest's revision differs")
        if entry.get("severity") != rule.get("severity"):
            problems.append(f"{path.stem}: the manifest's severity differs")
        if not (tests_dir / f"{path.stem}{TEST_SUFFIX}").is_file():
            problems.append(f"{path.stem}: no {path.stem}{TEST_SUFFIX}")
    stems = {path.stem for path in rule_files}
    problems += [
        f"{i}: in the manifest, with no rule file" for i in entries.keys() - stems
    ]
    tested = {
        path.name.removesuffix(TEST_SUFFIX)
        for path in tests_dir.glob(f"*{TEST_SUFFIX}")
    }
    problems += [f"{i}{TEST_SUFFIX}: tests no rule" for i in sorted(tested - stems)]
    return problems
