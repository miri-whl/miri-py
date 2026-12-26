"""Mark a deliberate site, and see a bare ignore fail

Some code breaks a rule on purpose: a boundary that reads raw JSON, a
script that must print. ast-grep's own `# ast-grep-ignore: <id>` comment
marks it. house-rules lists every finding such a comment hides, so a
reviewer still sees it, but doesn't count it against the ceiling.

A comment that names no rule hides every rule on its line, including
rules added later, so the check fails on it and says why.

Usage:
    python -m house_rules.examples.ignore_a_deliberate_site

Steps:
- Write a repo whose one finding sits under a named ignore comment.
- Judge it: the finding is listed as hidden, and the count is 0.
- Replace the comment with a bare one, and judge again: the check fails.

Category: general
Complexity: beginner
Tags: ignore comments, suppression, review
Estimated time: 5 minutes
Prerequisites: quickstart
Related patterns: quickstart, read_a_report_as_json
Key points:
- Name the rule in the comment: `# ast-grep-ignore: <rule id>`.
- A hidden finding is listed, not counted.
- A bare `# ast-grep-ignore` fails the check, wherever it is.
"""

from __future__ import annotations

from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Final

from house_rules.catalog import load_rule_set
from house_rules.check import Report, bare_problem, evaluate
from house_rules.config import Ceiling, ConfigError, load_settings, update_ceilings
from house_rules.examples import shipped_rules_off
from house_rules.scan import ScanError, scan_repo

#: The local rule the example breaks on purpose.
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
#: A command-line entry point, where printing is the job.
SOURCE_TEMPLATE: Final[str] = """\
def main():
    {comment}
    print("done")
"""
#: The comment that marks the site for this rule only.
NAMED: Final[str] = f"# ast-grep-ignore: {RULE_ID}"
#: The comment that names no rule.
BARE: Final[str] = "# ast-grep-ignore"
#: Where the source file sits in the repo.
SOURCE_PATH: Final[str] = "src/cli.py"


def write_repo(root: Path, comment: str) -> None:
    """Lay out the example repo, its one finding under `comment`.

    Args:
        root: The folder to write it in.
        comment: The ignore comment above the `print`.
    """
    (root / LOCAL_RULES).mkdir(parents=True, exist_ok=True)
    (root / LOCAL_RULES / f"{RULE_ID}.yml").write_text(RULE_YAML, encoding="utf-8")
    (root / "src").mkdir(exist_ok=True)
    source = SOURCE_TEMPLATE.format(comment=comment)
    (root / SOURCE_PATH).write_text(source, encoding="utf-8")
    settings = SETTINGS_TOML + shipped_rules_off()
    (root / "house-rules.toml").write_text(settings, encoding="utf-8")
    # A ceiling of 0: the repo allows no unmarked print at all.
    update_ceilings(root / "house-rules.toml", {RULE_ID: Ceiling(count=0, revision=1)})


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


def describe(report: Report) -> None:
    """Print what a check counted, hid and refused.

    Args:
        report: The verdict.
    """
    row = next(row for row in report.rules if row.rule.id == RULE_ID)
    print(f"  counted: {row.count} of a ceiling of 0")
    for finding in report.suppressed:
        print(f"  hidden, listed: {finding.path}:{finding.line} {finding.text}")
    for ignore in report.bare_ignores:
        print(f"  refused: {bare_problem(ignore)}")
    print(f"  check {'passed' if report.ok else 'failed'}")


def main() -> None:
    """Judge the same site under a named comment, then a bare one."""
    try:
        for label, comment in (("named", NAMED), ("bare", BARE)):
            with TemporaryDirectory() as folder:
                root = Path(folder)
                write_repo(root, comment)
                print(f"under a {label} comment ({comment}):")
                describe(judge(root))
    except (ConfigError, ScanError) as error:
        # Not a verdict about the code: the repo couldn't be checked at all.
        print(f"house-rules could not check this repo: {error}")


if __name__ == "__main__":
    main()
