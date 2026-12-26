"""Read a check's verdict as JSON

`house-rules check --format json` prints the whole verdict as one JSON
document: each rule's count, ceiling and verdict, the findings that
count, the ones an ignore comment hides, and the problems that failed
the check. A script that compares two tools, or a dashboard that tracks
counts over time, reads this instead of the text output.

This builds a small repo, renders its verdict with `render_json`, and
reads the rows back. It also shows the one error a reader of the file
must handle: a `house-rules.toml` that doesn't read raises
`ConfigError`, which is not a verdict about the code.

Usage:
    python -m house_rules.examples.read_a_report_as_json

Steps:
- Write a repo with one local rule and a ceiling for it.
- Render the verdict as JSON and read each rule's row.
- Break the settings file, and handle the error it raises.

Category: integration
Complexity: intermediate
Tags: json, reporting, automation, errors
Estimated time: 10 minutes
Prerequisites: quickstart
Related patterns: quickstart, ignore_a_deliberate_site
Key points:
- `render_json` gives every field of the verdict; nothing is summarised away.
- `ok` is the verdict; `problems` says why it failed.
- A settings file that doesn't read raises `ConfigError` before any scan.
"""

from __future__ import annotations

import json
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Final

from house_rules.catalog import load_rule_set
from house_rules.check import evaluate, render_json
from house_rules.config import ConfigError, load_settings
from house_rules.examples import shipped_rules_off
from house_rules.scan import ScanError, scan_repo

#: The local rule the example counts.
RULE_ID: Final[str] = "no-assert"
#: The rule, one per file, the file named for its id.
RULE_YAML: Final[str] = """\
id: no-assert
language: python
severity: warning
message: assert is stripped under python -O; raise instead
rule:
  kind: assert_statement
metadata:
  revision: 1
"""
#: Scan `src` and read the rule from `rules`. The shipped rules are turned
#: off after these keys, so this one is the only rule on.
#: Where the repo keeps its own rules, as the guide lays a repo out.
LOCAL_RULES: Final[str] = ".house-rules/rules"
SETTINGS_TOML: Final[str] = f'paths = ["src"]\nlocal-rules = ["{LOCAL_RULES}"]\n'
#: Allow one assert.
CEILINGS_TOML: Final[str] = "\n[ceilings]\nno-assert = { count = 1, revision = 1 }\n"
#: A settings file with a key the runner doesn't know.
BROKEN_TOML: Final[str] = 'paths = ["src"]\nceiling = 3\n'
#: The source file, with one assert.
SOURCE: Final[str] = """\
def half(number):
    assert number % 2 == 0
    return number // 2
"""


def write_repo(root: Path, settings: str) -> None:
    """Lay out the example repo.

    Args:
        root: An empty folder to write it in.
        settings: The text of its `house-rules.toml`.
    """
    (root / LOCAL_RULES).mkdir(parents=True, exist_ok=True)
    (root / LOCAL_RULES / f"{RULE_ID}.yml").write_text(RULE_YAML, encoding="utf-8")
    (root / "src").mkdir()
    (root / "src" / "maths.py").write_text(SOURCE, encoding="utf-8")
    (root / "house-rules.toml").write_text(settings, encoding="utf-8")


def report_json(root: Path) -> str:
    """Check a repo and render the verdict as `--format json` does.

    Args:
        root: The repo root.

    Returns:
        The JSON document.

    Raises:
        ConfigError: `house-rules.toml` doesn't read.
        ScanError: ast-grep couldn't run, or a rule file is malformed.
    """
    settings = load_settings(root)
    rule_set = load_rule_set(settings)
    return render_json(evaluate(settings, rule_set, scan_repo(settings, rule_set)))


def main() -> None:
    """Read one verdict as JSON, then meet the error a broken file raises."""
    with TemporaryDirectory() as folder:
        root = Path(folder)
        write_repo(root, SETTINGS_TOML + shipped_rules_off() + CEILINGS_TOML)
        try:
            document = json.loads(report_json(root))
        except (ConfigError, ScanError) as error:
            print(f"house-rules could not check this repo: {error}")
            return
        print(f"ok: {document['ok']}")
        for row in document["rules"]:
            if not row["on"]:
                continue
            ceiling = row["ceiling"]["count"] if row["ceiling"] else "none"
            rule_id, verdict = row["rule"]["id"], row["verdict"]
            print(f"  {rule_id}: {row['count']} of {ceiling} ({verdict})")

    with TemporaryDirectory() as folder:
        root = Path(folder)
        write_repo(root, BROKEN_TOML)
        # The runner refuses a key it doesn't know rather than ignoring it:
        # a misspelt `ceilings` would otherwise leave every rule unbounded.
        try:
            report_json(root)
        except ConfigError as error:
            print(f"broken settings refused: {error}")


if __name__ == "__main__":
    main()
