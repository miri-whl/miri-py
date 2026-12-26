"""Hold one rule at a ceiling

house-rules counts what each ast-grep rule finds in a repo and fails when
a count passes the ceiling the repo recorded. A ceiling lets a repo adopt
a rule it already breaks: today's count is written down, and from then
on the count may fall but never rise.

This builds a small repo in a temporary folder, with one source file and
one local rule, and runs the steps behind `house-rules check` and
`house-rules baseline` through the package's own functions. The same
steps from a shell are `house-rules baseline no-print` and
`house-rules check`.

Usage:
    python -m house_rules.examples.quickstart

Steps:
- Write a repo: a source file, a local rule and `house-rules.toml`, with
  the shipped rules turned off so the report shows the local one.
- Judge it: a rule with no ceiling fails the check.
- Record today's count as the rule's ceiling, and judge again.
- Add one more finding, and watch the check fail.

Category: general
Complexity: beginner
Tags: quickstart, ceilings, baseline, local rules
Estimated time: 5 minutes
Prerequisites: none
Related patterns: read_a_report_as_json, ignore_a_deliberate_site
Key points:
- A rule fails until the repo records a ceiling for it.
- `update_ceilings` rewrites only the `[ceilings]` table, so comments stay.
- The count may fall below the ceiling; one finding above it fails.
"""

from __future__ import annotations

from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Final

from house_rules.catalog import load_rule_set
from house_rules.check import Report, evaluate, render_text
from house_rules.config import Ceiling, ConfigError, load_settings, update_ceilings
from house_rules.examples import shipped_rules_off
from house_rules.scan import ScanError, scan_repo

#: The local rule this repo holds itself to.
RULE_ID: Final[str] = "no-print"
#: The rule, one per file, the file named for its id.
RULE_YAML: Final[str] = """\
id: no-print
language: python
severity: error
message: print in library code; use logging
rule:
  pattern: print($$$ARGS)
metadata:
  revision: 1
"""
#: The repo's settings: scan `src`, read the rule from `rules`. The shipped
#: rules are turned off, so this one is the only rule on.
#: Where the repo keeps its own rules, as the guide lays a repo out.
LOCAL_RULES: Final[str] = ".house-rules/rules"
SETTINGS_TOML: Final[str] = f'paths = ["src"]\nlocal-rules = ["{LOCAL_RULES}"]\n'
#: The source file, which already breaks the rule twice.
SOURCE: Final[str] = """\
def greet(name):
    print(f"hello {name}")


def leave(name):
    print(f"goodbye {name}")
"""
#: One more finding, added after the ceiling is recorded.
NEW_CODE: Final[str] = """

def shout(name):
    print(name.upper())
"""
#: Where the source file sits in the repo.
SOURCE_PATH: Final[str] = "src/app.py"


def write_repo(root: Path) -> None:
    """Lay out the example repo.

    Args:
        root: An empty folder to write it in.
    """
    (root / LOCAL_RULES).mkdir(parents=True, exist_ok=True)
    (root / LOCAL_RULES / f"{RULE_ID}.yml").write_text(RULE_YAML, encoding="utf-8")
    (root / "src").mkdir()
    (root / SOURCE_PATH).write_text(SOURCE, encoding="utf-8")
    settings = SETTINGS_TOML + shipped_rules_off()
    (root / "house-rules.toml").write_text(settings, encoding="utf-8")


def judge(root: Path) -> Report:
    """Scan a repo and judge its counts, as `house-rules check` does.

    Args:
        root: The repo root.

    Returns:
        The verdict.

    Raises:
        ConfigError: `house-rules.toml` doesn't read.
        ScanError: ast-grep couldn't run, or a rule file is malformed.
    """
    settings = load_settings(root)
    rule_set = load_rule_set(settings)
    return evaluate(settings, rule_set, scan_repo(settings, rule_set))


def record_ceiling(root: Path, report: Report) -> None:
    """Write today's count as the rule's ceiling, as `house-rules baseline` does.

    Args:
        root: The repo root.
        report: The verdict whose count becomes the ceiling.
    """
    row = next(row for row in report.rules if row.rule.id == RULE_ID)
    ceiling = Ceiling(count=row.count or 0, revision=row.rule.revision)
    update_ceilings(load_settings(root).file, {RULE_ID: ceiling})


def main() -> None:
    """Walk a repo from no ceiling, to within it, to one over."""
    with TemporaryDirectory() as folder:
        root = Path(folder)
        write_repo(root)
        # A missing ast-grep binary or a malformed rule is a ScanError, and
        # a settings file that doesn't read is a ConfigError. Neither is a
        # verdict about the code, so neither is reported as a pass or fail.
        try:
            first = judge(root)
            print("1. no ceiling recorded yet:")
            print(render_text(first))

            record_ceiling(root, first)
            print("2. after recording the ceiling:")
            print(render_text(judge(root)))

            with (root / SOURCE_PATH).open("a", encoding="utf-8") as source:
                source.write(NEW_CODE)
            print("3. after one more print:")
            print(render_text(judge(root)))
        except (ConfigError, ScanError) as error:
            print(f"house-rules could not check this repo: {error}")


if __name__ == "__main__":
    main()
