# API reference

The `house-rules` command is built from four steps, and each step is a function a script can call directly: read the
settings, gather the rules, scan the repo, and judge the scan. The three examples call them in that order. A script
that needs one rule's count, or a report in its own format, starts from the same calls.

```python
from pathlib import Path

from house_rules.catalog import load_rule_set
from house_rules.check import evaluate, render_text
from house_rules.config import ConfigError, find_root, load_settings
from house_rules.scan import ScanError, scan_repo

try:
    settings = load_settings(find_root(Path.cwd()))
    rule_set = load_rule_set(settings)
    report = evaluate(settings, rule_set, scan_repo(settings, rule_set))
except (ConfigError, ScanError) as error:
    raise SystemExit(f"house-rules: {error}") from error
print(render_text(report))
```

## Reading the settings: `house_rules.config`

| Name | What it does |
|---|---|
| `find_root(start)` | Returns the nearest folder above `start` that holds `house-rules.toml`, else the nearest that holds `.git`, else `start` itself. |
| `load_settings(root)` | Reads `house-rules.toml` at `root` into a `Settings`, or gives the defaults when there is no file. Raises `ConfigError` on an unknown key, a key of the wrong type, or a `paths` entry that doesn't exist. |
| `update_ceilings(path, updates)` | Writes `Ceiling` values by rule id into the file and leaves every other line as it was. A missing file is created. Raises `ConfigError` when the result doesn't read back as written. |
| `Ceiling(count, revision)` | The most findings a rule may have, and the rule revision they were counted at. |
| `Settings` | The keys of [Configuration](configuration.md), plus `ceiling(rule_id)`, `is_exempt(rule_id, path)` and `is_scanned(path)`. |
| `ConfigError` | The settings or a local rule can't be read, or the file can't be rewritten safely. |

## Gathering the rules: `house_rules.catalog`

`load_rule_set(settings)` returns a `RuleSet`, holding the shipped rules first and the repo's local rules after them,
sorted by id. `RuleSet.active()` gives the rules that are on, and `RuleSet.get(rule_id)` finds one. Each `Rule`
carries its `id`, its `origin` (`shipped` or `local`), its `revision` and its `severity`. The function raises
`ConfigError` when a local folder is missing, a local rule file breaks the one-rule-per-file layout, two rules share
an id, or `off` names a rule that doesn't exist.

## Scanning: `house_rules.scan`

`scan_repo(settings, rule_set)` runs ast-grep over `paths` and returns a `ScanResult` with three parts:

- `findings`: the findings that count;
- `suppressed`: the findings an ignore comment hides, which are listed and not counted;
- `bare_ignores`: the ignore comments that name no rule.

`ScanResult.counts()` gives the counted findings per rule id. Each `Finding` has `rule_id`, `path`, `line`,
`column`, `end_line`, `end_column`, `message`, `severity` and `text`. `scan_repo` raises `ScanError` when ast-grep is
missing, fails, or writes output the runner can't read.

## Judging: `house_rules.check`

`evaluate(settings, rule_set, result)` returns a `Report`. Its `ok` is the verdict `check` exits on. `rules` holds a
`RuleRow` per rule, with its `count`, its `ceiling` and a `verdict` of `within-ceiling`, `over-ceiling`, `no-ceiling`,
`stale-revision` or `off`. `problems` holds what failed, and `notes` what passed with advice, such as a ceiling to
lower. `Report.failing_findings()` gives the findings of the rules that failed.

`with_base(report, base, new)` returns the same verdict narrowed to the new findings, as `check --base` prints it:
`base` holds the ref, `new_findings` the new findings, and `Report.shown_findings()` gives the findings the report
lists and marks. Without a base, `shown_findings()` is `failing_findings()`.

Three functions print a report, one per `--format` of `check`: `render_text`, `render_github` and `render_json`. The
JSON is the `Report` itself, so its keys are the field names above. `render_text(report, every=True)` and
`render_github(report, every=True)` list every finding that counts, as `check --all` prints them.
`bare_problem(ignore)` gives the message `check` prints for one bare ignore comment.

## Comparing with a commit: `house_rules.history`

`require_commit(root, ref)` returns the commit a ref names, and raises `GitError` when git can't find it.
`new_since(settings, rule_set, commit, findings)` reads each finding's file as that commit has it, scans the copies
with the same rules, and returns the findings the copies lack. `new_findings(now, before, now_text, before_text)`
does the comparison for one file's two scans and texts, as [Commands](commands.md) describes under `--base`. The
edit hook uses the same function against HEAD.

## Finding the shipped files

The package also exposes the MIRI discovery functions from `house_rules` itself. `get_docs_dir()` returns the folder
that holds these pages, `get_examples_dir()` and `list_examples()` find the examples, and `show_quickstart()` returns
the quickstart's source. When an install has the files stripped, `list_examples()` and `show_quickstart()` return an
empty value rather than raise.
