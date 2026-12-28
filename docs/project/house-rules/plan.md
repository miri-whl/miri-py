# House rules: one ast-grep rule set for miri-py, arghos and wayfinder

**Status**: 🚧 H0 built on December 23 (package, runner and CI job), H0b (an agent-ready wheel and its user
guide) after it, and H1 (the rules, drafted beside their scripts and matched to them) after that. H1b (ready for
other teams: three runner fixes and the README) built on December 24, then H2 (`make audits` and CI on `house-rules
check`, seven commits) and H3 (the Claude hooks on the runner), checked in a live Claude session on December 24.
The owner tags `house-rules-v0.1.0` once H3 is committed (decision 17). H4b, house-rules 0.1.1, was prepared on
December 25, 2026, without a tag.
**Priority**: MEDIUM. It replaces gates that already work, and they keep running until it lands.
**Estimated duration**: eight steps; H2 is one commit per rule
**Branch**: `feat/shared-layout-j4-rules` (the owner keeps one branch)
**Predecessor**: `docs/project/type-sweep/plan.md`, whose T0 built the gates and hooks this package generalises

## Why this phase exists

A proposal written on December 23 for another Patitur repo suggests ast-grep
(https://ast-grep.github.io) as the home for house rules about what code looks like. Each rule is one YAML file
with its own test. The same rule files can run in the editor, in a Claude Code hook, in a commit hook, in CI and in
one-off rewrites. ast-grep has no baselines. The proposal adds a small runner to hold them. Its trial rebuilt five
existing checks and matched them, and it left three lessons:

- Compare each rule with the checker it replaces before deleting the checker. Two draft rules in the trial were
  wrong without anyone noticing: one raised 3 false alarms, and one missed 509 cases.
- Keep one rule per file. A yamlfix hook removed the separators in a file that held several rules and broke it.
- Choose when to add the dependency, because `poetry install` downgrades packages that are newer than the lock.

The proposal also gives a decision tree for where a new rule belongs. Use Ruff or mypy if they already do it. Use a
Python checker if the rule needs real types or several files at once. Use import-linter or Ruff's TID251 for a rule
about imports alone. Use ast-grep if the rule can be written as "code that looks like this".

miri-py already does by hand what the proposal describes:

- `scripts/claude_hooks.py` runs after every edit (`edit`, from line 119). It counts problems in the file as it is
  and as `git show HEAD:path` has it (line 109), and exits 2 when a count rose (line 56). At the end of a turn
  (`stop`, from line 168) it runs the gates at the ceilings it parses out of `make/test.mk` (lines 57 and 154). It
  blocks a turn only once, so a ceiling the agent can't meet never traps it (line 202).
- The `audits` target in `make/test.mk:143-157` holds each script at a ceiling. CI runs the same commands
  (`.github/workflows/ci.yml:260-313`), and so does the pre-commit hook (`.pre-commit-config.yaml:40-46`).

The proposal says its Claude hook "has not been run inside a real Claude session". Ours has. On December 23 its
edit check blocked edits to `miri-framework/src/miri_framework/foreign.py` more than once for added `dict`/`list`
shape tests. That is why the hook gained the `BOUNDARY` set of modules where foreign JSON enters
(`scripts/claude_hooks.py:49`, landing with type sweep T1). Its stop check also held the end of a turn when a
type gate failed.

Each of these checks is its own script, written for miri-py's layout. arghos and wayfinder want the same rules,
and today each would have to copy the scripts and then maintain its own copy. This phase moves the rules that
ast-grep can express into one package, so a rule is written, tested and fixed in one place.

## Decided by the owner on December 23

1. **Location.** A `house-rules/` folder in miri-py, beside `miri-framework/`, with its own pyproject, version and
   CI job. It shares no code with miri, so it can move to its own repo later unchanged.
2. **Delivery.** arghos and wayfinder add a git dependency on a tag. wayfinder uses Poetry, for example
   `house-rules = {git = "...", tag = "house-rules-v0.1.0", subdirectory = "house-rules"}`. arghos installs
   with pip from a setuptools project, so it adds
   `"house-rules @ git+<remote>@house-rules-v0.1.0#subdirectory=house-rules"` to its `dev` extra. miri-py was
   private when this plan was written, so each team needed read access to it. It has been public since December 25,
   2026, and the install needs no access.
3. **Contents.** The YAML rules plus a small runner: a `house-rules` command that adds per-rule ceilings read from
   the consuming repo's own file, the per-edit comparison with HEAD for the Claude hook, and the end-of-turn gate. A
   repo calls that one command from pre-commit, CI and `.claude/settings.json`. The wheel depends on `ast-grep-cli`
   pinned, so installing it installs ast-grep.
4. **Order.** Type-sweep T1 finishes first. This package is built after, as its own commits.
5. **Scope.** The package serves three repos: miri-py, arghos and wayfinder. It does not go into
   `patitur-common`, and it is not offered to the other Patitur repos the proposal covers. The folder in miri-py,
   built as its own wheel, is the home. A separate repo was weighed and turned down: in miri-py, a rule and the
   code it gates change in one PR, where a separate repo would need two.

The owner answered the open questions the same day:

6. **No driver or mypy plugin yet.** The first release ships ast-grep rules and ceilings. A driver (class index,
   type queries, cross-file joins) or a mypy plugin is added only when a rule for one of the three repos can't be
   written without it. mypy's plugin interface can change between versions, so it waits for a rule that needs it.
   On December 27 the owner added refactoring commands to the package, built on Pyrefly behind an optional extra.
   [The Serena plan](../serena/plan.md) describes them. The rules still use ast-grep alone.
7. **Switch order.** H2 keeps the order below, starting with `raw-json-dict` at 0.
8. **Ceilings.** Each repo keeps them in `house-rules.toml` at its root, not in `pyproject.toml`.
9. **Ignore comments.** A finding under `# ast-grep-ignore: <id>` is left out of the count and listed in the
   report. The comment marks a site as deliberate, as the hook's `BOUNDARY` set does today. The bare form, with
   no rule id, is still rejected.
10. **Ownership.** The owner of miri-py approves every change to a shared rule, as a miri-py PR. arghos or
    wayfinder propose a rule by asking; a rule only one repo wants goes in that repo's `local-rules`.
11. **mypy's `--disallow-any-generics`** goes on for miri-py, with per-module overrides for today's debt, in
    its own commit before H2 switches `bare-container-annotation`. mypy then holds bare containers too, quoted
    annotations included. The ast-grep rule stays for the fast per-edit check.
12. **Ruff's ANN401 stays off, and `import_direction_audit.py` stays a script.** `any-in-annotation` covers all
    10 sites where ANN401 sees 2, and miri-py's other import rules already live in `tests/unit/test_layout.py` and
    `tests/unit/test_layers.py`. Revisit import-linter if arghos or wayfinder need import contracts.

## Decided by the owner on December 24

Other teams are waiting for the package, so their needs come before the steps that only move miri-py's own gates.

13. **Order.** H1b comes before H2 and H3: fix the three runner bugs H0b found, write the README, check an install
    from a scratch repo, and then tag `house-rules-v0.1.0`. The tag follows H1b instead of waiting for H3. The owner
    tags.
14. **CI marks (bug 1).** `check` gains `--base REF`. Each file that holds a finding of a failing rule is compared
    with the same file at REF, the way the edit hook compares with HEAD, and only the new findings are listed and
    marked. A file REF doesn't have counts all its findings as new. The verdict and the exit code don't change with
    `--base`, and without it `check` behaves as before. A REF git can't resolve is an error, exit 2.
15. **Bare comments in the edit hook (bug 2).** The edit hook also blocks when the edited file has more bare
    `# ast-grep-ignore` comments than HEAD's copy, with the message `check` gives for one.
16. **No commit yet (bug 3).** With no HEAD, the edit hook exits 0 and prints nothing. The Stop hook and CI still
    run the full check.
17. **The tag waits for H3.** Later the same day, the owner chose to hand the package to other teams only once
    miri-py runs on it, so the tag follows H3 again, as before decision 13. H1b still comes first, and H2 and H3
    follow it.

## What was checked, and how

The facts in this section were checked on December 23 in a scratch virtualenv with `ast-grep-cli` 0.51.4. Draft rules lived in
the scratchpad and were never written into the repo. The repo was only read. Another session was editing
`miri-framework/` for T1 at the same time. The counts are for the working tree on that day, and they moved
between runs: bare containers went from 39 to 38, and the script and the rule moved together.

| Fact | How it was checked |
|---|---|
| `ast-grep-cli` 0.51.4 has binary wheels for macOS, manylinux 2.28 (x86_64, aarch64) and Windows, 9 to 18 MB each. There is no musllinux wheel. | PyPI's JSON API for the release |
| The wheel installs `ast-grep` and also `sg` | `ls` of the virtualenv's `bin` |
| A Poetry 2.2 git dependency with `tag` and `subdirectory` installs a package with its YAML rules as package data, and pulls in `ast-grep-cli` | A scratch git repo with a `house-rules/` folder and tag `house-rules-v0.1.0`, installed into a scratch consumer with `poetry install` |
| `ast-grep scan -c <config>` works with a config outside the scanned project, and `ruleDirs` resolve against the config file | Scanning miri-py with a config in the scratchpad, and with the installed package's config |
| A generated sgconfig.yml may list several `ruleDirs` by absolute path, so shipped and repo-local rules combine | A temporary config listing two directories |
| Two rules with the same `id` stop the scan ("Duplicate rule id") | The same rule in both directories |
| A rule's `files:` and `ignores:` globs match the path as it was passed on the command line. A `**/` glob matches either way, and a repo-relative glob matches only when ast-grep runs from the repo root with relative paths. | One rule, four glob forms, run from the repo root and from another directory |
| `--globs '!**/_miri.py'` drops files from a scan | Bare-container count with and without it (42 and 38) |
| `# ast-grep-ignore: <id>` works at the end of the line and on the line above; a comma list names several rules; a bare `# ast-grep-ignore` silences every rule on the line; `# noqa` does nothing | A probe file |
| `scan --stdin` accepts only one rule, so the runner must write HEAD's copy of a file to a temporary file | `scan -c ... --stdin` |
| `scan` exits 1 when any finding has severity `error`, with or without `--json` | Exit codes |
| `metadata:` in a rule comes back in `--json` output with `--include-metadata` | A rule with `metadata: {revision: 2}` |
| `ast-grep test` reads `testConfigs` from sgconfig.yml; tests are `<dir>/<id>-test.yml` with `valid` and `invalid` lists; `-U` writes snapshots to `<dir>/__snapshots__/<id>-snapshot.yml`; `--skip-snapshot-tests` skips them; a failing case exits non-zero | Two rule tests, one deliberately wrong |
| `ast-grep lsp -c <config>` takes a config path | `ast-grep lsp --help` |
| A scan of both source trees (406 files) with seven draft rules takes 0.04 s. `bare_generic_audit.py` alone takes 0.76 s. | Timed runs |

## Package layout

```
house-rules/
  pyproject.toml              name house-rules, its own version, depends on ast-grep-cli==0.51.4
  README.md                   the adoption guide (step H1b), pointing into docs/
  sgconfig.yml                for development only: ruleDirs and testConfigs below
  src/house_rules/
    sgconfig.yml              shipped: ruleDirs: [rules]
    docs/                     the user guide, shipped in the wheel (step H0b)
    examples/                 runnable examples, shipped in the wheel (step H0b)
    _miri.py                  the MIRI discovery functions, written by `miri build`
    agent-metadata/           written by `miri build`; gitignored, as miri-py's own is
    rules/<id>.yml            one rule per file, file name equal to the id
    manifest.json             id, revision, severity and what each rule replaced, for the runner
    cli.py                    the house-rules command
    config.py                 reads the consumer's house-rules.toml
    scan.py                   writes the merged sgconfig, runs ast-grep, counts per rule
    hooks.py                  the Claude Code edit and stop modes
    history.py                reads a file as a commit has it, and sorts new findings from old (H1b)
  rule-tests/<id>-test.yml    valid and invalid cases per rule
  rule-tests/__snapshots__/
  tests/                      pytest for the runner
```

The build backend is setuptools, as in `miri-framework/pyproject.toml`. `requires-python` is `>=3.11` so the
runner reads TOML with the standard library. The runner reads `manifest.json` instead of the YAML. Its only
runtime dependency is then `ast-grep-cli`. A package test checks that the manifest matches the rule files, that each
file holds one rule, and that each rule has a test file. The rule tests and their snapshots stay in the repo and are
not shipped, because consumers never run them.

The root `pyproject.toml` lists the packages miri-py ships (`pyproject.toml:73-75`); `house_rules` stays out of
that list. miri-py installs the working copy as a dev dependency by path. Its gates always run the rules as they are on the
branch. Other teams run a tagged release.

## The runner

| Command | What it does |
|---|---|
| `house-rules check` | Scans the configured paths with shipped and local rules, counts per rule, and fails on a count above its ceiling, a rule with no ceiling, a rule whose revision is newer than its recorded ceiling, or a bare `# ast-grep-ignore` with no rule id. Under a ceiling it passes and says to lower it, as the scripts do now. `--format github` prints annotations for CI. `--base REF` lists and marks only the failing rules' findings that REF's copy of their file lacks (H1b). |
| `house-rules baseline [ID ...]` | Writes the current count and revision into the ceilings table for the named rules, or for every rule without one. Meant for a deliberate PR. |
| `house-rules hook edit` | Claude Code PostToolUse. Reads the hook's JSON on stdin, scans the edited file as it is and as HEAD has it, and exits 2 with the rule, line and message for each rule whose count rose, and for each bare `# ast-grep-ignore` the edit added. With no HEAD it exits 0. |
| `house-rules hook stop` | Claude Code Stop. If a file under the configured paths differs from HEAD, runs `check` and then the repo's own extra commands; exits 2 the first time and only reports when `stop_hook_active` is set. |
| `house-rules rules` | Lists every rule: shipped or local, on or off, ceiling, current count, revision. |
| `house-rules config` | Writes the merged sgconfig.yml into `.house-rules/` (gitignored) for the editor's language server and for one-off `ast-grep run` or rewrites. |

Both hook modes exit 0 on anything they can't judge, as `scripts/claude_hooks.py:22-24` does today, because a hook
that fails on its own bugs blocks work for no reason.

### How shipped and local rules combine

ast-grep reads one sgconfig.yml and can't merge two. The runner writes a temporary sgconfig.yml that lists the
shipped `rules/` directory and each repo-local directory by absolute path. Shipped rules that the repo turned off are
passed as `--off=<id>`. Rule ids must be unique, and a repo can't redefine a shipped rule. It turns the shipped one
off instead, and writes its own under a new id.

The runner runs ast-grep from the repo root with repo-relative paths, so a local rule's `files:` and `ignores:`
globs mean what their author expects. Shipped rules carry no path globs, because they can't know a consumer's
layout. Per-repo path exemptions go in the consumer's file, and the runner drops those findings from the JSON
before it counts. `exclude` globs go to ast-grep as `--globs '!<glob>'`.

For the edit hook, the runner writes HEAD's copy of the file under the same relative path in a temporary
directory and scans both copies with the same config. `--stdin` can't be used, because it takes only one rule.

### The consumer's file

A repo keeps its settings in `house-rules.toml` at its root. Ceilings change by PR. The runner rewrites only the
`[ceilings]` table, and the rest of the file keeps its comments. miri-py's file after step H2 would read:

```toml
paths = ["src/miri_py", "miri-framework/src/miri_framework"]
exclude = ["**/_miri.py"]            # generated discovery modules, as bare_generic_audit.py:62
local-rules = [".house-rules/rules"]  # this repo's own rule directory (H1; moved in H4c)
off = []

[ceilings]                           # written by `house-rules baseline`
bare-container-annotation = { count = 38, revision = 1 }
any-in-annotation = { count = 10, revision = 1 }
raw-json-dict = { count = 0, revision = 1 }
outcome-status-compare = { count = 0, revision = 1 }

[exempt]                             # findings dropped before counting
raw-json-dict = [
  "miri-framework/src/miri_framework/json_types.py",
  "src/miri_py/features/score/engine/probes/discovery_apis.py",
]
isinstance-shape-test = [
  "miri-framework/src/miri_framework/foreign.py",
  "miri-framework/src/miri_framework/operators/expectations.py",
  "miri-framework/src/miri_framework/documents/**",
]
outcome-status-compare = ["miri-framework/src/miri_framework/engine/findings.py"]

[hooks]
stop-also = ["poetry run basedpyright", "poetry run python scripts/isinstance_audit.py --ceiling 277"]
```

`[exempt]` carries what is hard-coded today: `ALIAS_HOMES` in `scripts/raw_json_dict_audit.py:37`, and `BOUNDARY`
and `BOUNDARY_FOLDERS` in `scripts/claude_hooks.py:49-57`. `stop-also` keeps the gates that stay in Python inside the one Stop hook.

## Versioning

A release can change what a consumer's CI counts. The runner therefore fails on any rule whose count it has no
record for. Each
rule has a `revision` in the manifest, starting at 1. The ceilings table records the revision each count was taken
at. `check` refuses to pass while a rule has no ceiling, or while the shipped revision is newer than the recorded
one, and it names the command that fixes it:

```
house-rules: enum-no-str-alias is new in house-rules 0.2.0 and has no ceiling here.
Run `house-rules baseline enum-no-str-alias` and commit the change in its own PR.
```

Upgrading is already a deliberate PR, because the tag in `pyproject.toml` changes. That PR carries the new
baselines, and the reviewer sees each new count beside the version that caused it. A team that wants a new rule at
zero from the start fixes its findings in the same PR, or turns the rule off.

| Change | Version part | Revision |
|---|---|---|
| A new rule | minor | 1 |
| A rule that now finds more, from a fixed miss or a wider pattern | minor | +1 |
| A rule that now finds less, from a fixed false alarm | patch | unchanged; counts fall and `check` says to lower the ceiling |
| A new message, note or test | patch | unchanged |
| A rule removed or renamed, a config key changed, a runner command changed | major | not applicable |
| A new pinned `ast-grep-cli` | minor | +1 on every rule whose count changes on miri-py |

Before 1.0.0 a major change bumps the minor part, and the release notes say so. Tags are `house-rules-vX.Y.Z`.
miri-py's release workflow triggers only on tags matching `v*` (`.github/workflows/release.yml:7`). A
house-rules tag never starts a miri release.

## The first rules

Each rule was drafted in the scratchpad and run over both source trees beside the script it would replace. The
counts compare finding sets by file and line.

| Rule | Ships | Replaces or fills | Script count | Draft rule count |
|---|---|---|---|---|
| `bare-container-annotation` | wheel | `scripts/bare_generic_audit.py`, ceiling 38 | 38 | 38, the same lines |
| `any-in-annotation` | wheel | `scripts/untyped_audit.py`, ceiling 10, and the hook's `Any` count | 10 | 10, the same lines |
| `raw-json-dict` | wheel | `scripts/raw_json_dict_audit.py`, ceiling 0 | 0 | 0 after the two exempt modules (3 before) |
| `isinstance-shape-test` | wheel | the hook's shape count (`scripts/claude_hooks.py:89-96`), never gated | 174 | 174, the same count in every file |
| `outcome-status-compare` | miri-py only | type sweep T2 | 15 (T2's table) | 15 outside `engine/findings.py` |
| `enum-no-str-alias` | wheel | nothing today | none | 7, three of them in `linter/` |
| `nested-if-in-loop` | wheel, as a warning | nothing today | none | 3; a Python AST scan finds the same 3 |

Notes on each:

- `bare-container-annotation` misses quoted annotations: ast-grep doesn't parse the inside of a quoted annotation such as `"dict"`, and
  the script does (`scripts/bare_generic_audit.py:112-116`). No quoted bare container exists today. The decision
  tree points first at mypy: `--disallow-any-generics` finds 58 places (62 with the two `_miri.py` copies), the 33
  lines this rule finds plus 25 more. 23 of those are in `linter/`, which 0.14.0 deletes, and 2 are
  `subprocess.Popen` in `reporting/chrome_pdf.py`. mypy also reads quoted annotations. This rule stays for the
  fast per-edit check and for teams whose mypy is less strict. The mypy flag for miri-py is listed under Open.
- `any-in-annotation` counts `Any` and `object`, as the script does (`scripts/untyped_audit.py:33`). The
  script counts once per annotation and the rule once per name, so `dict[Any, Any]` would count 2 against 1. No
  such annotation exists today. The edit hook counts only `Any` (`scripts/claude_hooks.py:55`). With this rule,
  the hook and the gate count the same thing. Ruff's ANN401 sees 2 of the 10, those in signatures, and it is switched off in
  `pyproject.toml:344`. The shared rule should skip `__eq__(self, other: object)`, which typeshed requires.
- `raw-json-dict` has no site in the repo to compare. A seeded file held each form the script names (`dict[str,
  Any]`, `dict[str, JsonValue]`, `Dict[...]`, a scalar union, `Union[...]`, a `TypeAlias` value, a bare alias
  assignment, and a `@model_serializer` return it exempts), and the script and the rule both found the same 8 in it. The script's
  substring match would also catch `OrderedDict[str, JsonValue]`, and the rule would not.
- `isinstance-shape-test` is today only an edit-time ratchet. With a ceiling of 174 it becomes a gate as
  well, and T3 to T5 lower it.
- `outcome-status-compare` lives in miri-py's `.house-rules/` (`house-rules-local/` until H4c), because `OutcomeStatus`
  is miri's own type.
  The pattern takes any `X is OutcomeStatus.Y` (and `is not`, `==`, `!=`). It catches the two `status is ...`
  comparisons in `reporting/lint_report.py:76-78`, and they bring the count outside `engine/findings.py` to T2's
  15. `CheckOutcome` itself is in `miri-framework/src/miri_framework/engine/findings.py:267`. T2 has landed, and
  one comparison is left: `ConformanceCheck.failed()` in `cli/conformance.py`, a row model asking its own field.
  It takes a `# ast-grep-ignore: outcome-status-compare` when the rule lands, and the ceiling is 0.
- `enum-no-str-alias` keeps the id the December 23 proposal gave the same rule. Its constraint `^[A-Z]\w*[a-z]\w*$` keeps `ALARM_STATUS` from matching as an enum name. With that
  constraint, and with a looser one, it finds the same 7 here. It knows an enum only by its naming style, because
  ast-grep has no types.
- `nested-if-in-loop` holds the rule from `.claude/skills/engineering-standards/docs/arrow-anti-pattern.mdc`:
  invert a condition and `continue`, instead of nesting. The draft flags an `if` inside the body of an `if` inside
  the body of an `if`, inside a loop, which leaves flat `elif` chains alone. This rule carries the most risk of the
  set. Its draft doesn't stop at a nested function, so an `if` in a function defined inside a loop counts. It
  can't tell a guard from real branching, so it starts as a warning with a ceiling of 3. Ruff's PLR1702 is the
  nearest existing rule. It is a preview rule in Ruff 0.6.9, it counts every kind of block (`for`, `with`, `try`,
  `if`), and at a limit of 3 it reports 24 functions here, so it answers a different question.

## What stays in Python

These need types, several files at once, or miri's own data, so the decision tree keeps them out of ast-grep:

| Script | Why it stays |
|---|---|
| `isinstance_audit.py` | It asks basedpyright for the declared type of every tested value (`scripts/isinstance_audit.py:10-12`). 290 loose calls on the working tree during T1, ceiling 336. |
| `dead_constant_audit.py` | It resolves each import to the module that declares the constant, across files. |
| `file_size_audit.py` | It counts lines, which is not a code shape. |
| `check_id_audit.py` | It checks each `MIRI-*` literal against the standard's registry. |
| `conformance_map_audit.py` | It reads which checks miri-py's own tests pin. |
| `declarative_audit.py` | It counts miri's rule files by operator. |
| `index_literal_audit.py` | It might fit ast-grep. Not drafted or measured. |
| `import_direction_audit.py` | Imports alone, so the tree says import-linter or Ruff TID251. Listed under Open. |

## Steps

Each step ends with `make qa-quick`, `make mypy-check`, `make test-ci` and `make audits` green.

### H0. Package skeleton and its CI

- [x] `house-rules/` with `pyproject.toml` (setuptools, version 0.1.0, `ast-grep-cli==0.51.4`), the shipped and
      the development sgconfig.yml, an empty `rules/` and `manifest.json`.
- [x] The runner: `check`, `baseline`, `rules`, `config`, and `hook edit` and `hook stop`, with pytest for each.
      The tests run the real `ast-grep` on small fixture repos.
- [x] Package tests: one rule per file, file name equal to the id, manifest in step with the files, a test file per
      rule.
- [x] Its own CI job, in its own workflow file filtered on `house-rules/**`, so the folder and its workflow can move
      together: ruff, mypy, pytest, `ast-grep test`, then build the wheel, install it in a clean virtualenv and run
      `house-rules rules`.
- [x] miri-py adds it as a dev dependency by path. Nothing in `make audits`, CI, pre-commit or `.claude/` changes.
- [x] Done when: the job is green, and `poetry run house-rules rules` in miri-py lists no rules. The job's steps
      passed when replayed locally in a fresh Python 3.11 virtualenv. Its first run on GitHub waits for the push.

#### What H0 built

The package is `house-rules/`. Its `pyproject.toml` builds with setuptools, at version 0.1.0, and needs only
`ast-grep-cli==0.51.4` at runtime; a `dev` extra holds its own checks. The runner is seven modules in
`src/house_rules/`. Four are the plan's `cli.py`, `config.py`, `scan.py` and `hooks.py`. `catalog.py` reads the
shipped and local rules, `check.py` judges a scan and prints it as text, GitHub annotations or JSON, and
`constants.py` holds every literal. The package has 73 tests. The workflow is
`.github/workflows/house-rules.yml`, and miri-py's dev group installs the package with
`house-rules = {path = "house-rules", develop = true}`. The lock gains `ast-grep-cli` 0.51.4 and `house-rules`
0.1.0 and changes nothing else.

Building it settled these points, each smaller than the plan's wording or added to it:

- `ast-grep test` exits 4 when it finds no test, so the CI step runs it only when `rule-tests/` holds a test file
  and otherwise prints a line saying why. The package tests require a test file for every rule, so from H1 the
  step always runs. A rule test with a wrong case also exits 4, so a wrong case still fails the job.
- Each empty folder holds a `.gitkeep`, because git keeps no empty folder. `rules/.gitkeep` also ships in the
  wheel, so the shipped `sgconfig.yml` names a folder that exists; ast-grep exits 6 on a rule folder it can't read.
- ast-grep drops a finding under an ignore comment and reports nothing about it. To list such findings, the runner
  copies each scanned file that holds the comment into a temporary folder, with the word `ast-grep-ignore`
  replaced by `house-rules-off`. The two words are the same length, so lines and columns stay put. It scans the
  copies with the same rules, and lists what the copies have and the real files lack.
- The runner takes the list of files a scan read from ast-grep's `--inspect=entity` lines on stderr, so it judges the
  same files ast-grep scanned. A file ast-grep skips, such as an empty one, is listed without a language and is
  left out. That format belongs to the pinned 0.51.4. A new pin is a minor release anyway (Versioning), and the
  tests would catch a changed format. With no rule on, `check` runs no scan at all.
- The runner finds a bare `# ast-grep-ignore` line by line. A rule can't find it, because the bare comment
  suppresses every rule on its line, the comment's own match included.
- `--globs` skips files inside a folder ast-grep scans, but not a file named on the command line. The edit hook
  scans one named file, so it applies `exclude` itself, with a matcher that reads globs as `.gitignore` does.
  `[exempt]` takes a path or the same kind of glob.
- The runner reads a local rule's `id`, `severity` and `metadata.revision` line by line, so it needs no YAML
  library. A local rule keeps the shipped layout, one rule per file and the file named for its id, and `check`
  exits 2 when one doesn't. A local rule with no revision is at revision 1.
- `check` fails when a ceiling's recorded revision differs from the rule's, newer or older, and names
  `house-rules baseline <id>` as the fix.
- `off` naming no rule is an error. A `[ceilings]` or `[exempt]` entry naming no rule is a note, so a rule removed
  in a release doesn't break a consumer's CI.
- `check` exits 0 on a pass, 1 on a failure and 2 when it can't run (a bad `house-rules.toml`, or ast-grep
  failing). The hooks exit 0 or 2, and 0 on anything they can't judge.
- For a rule whose count rose, the edit hook lists the findings whose matched code HEAD's copy has fewer of. When
  the code only moved, it lists every finding of the rule.
- The stop hook counts a new untracked file under `paths` as a change. It skips a `stop-also` command that can't
  start, because it can't judge that command.
- `config` writes `.house-rules/.gitignore` holding `*`, so a consumer adds no `.gitignore` line.
- The workflow's path filter also lists the workflow file, so a change to the job runs it.
- One miri-py test changed. `tests/unit/test_every_source_root_is_gated.py` fails on any `*/src` folder that
  `make` and `ci.yml` don't lint, and `house-rules/src` is one. The plan keeps the package out of both, so the
  test now lists `house-rules` as a folder with its own workflow, and a new case checks that the workflow runs in
  the folder with ruff over `src` and with mypy.
- The fixture repos in the tests build HEAD with `git fast-import` and `git read-tree`, inside pytest's temporary
  folder, so no test runs `git add` or `git commit`.

### H0b. An agent-ready wheel, and its user guide

Added on December 23, before H1. The H0 wheel scored conformance 19 and health 40.8 under `miri score`, with 11
MUST failures: it shipped no agent-metadata, so most checks had nothing to read.

- [x] `house-rules/src/house_rules/docs/`, ten pages: an index, getting started, configuration, commands, ignore
      comments, local rules, Claude Code hooks, upgrading, troubleshooting and an API reference. Each passes the
      arghos lint with `--ban-em-dash` and has no clarity finding.
- [x] Three runnable examples in `house_rules.examples`: `quickstart`, `ignore_a_deliberate_site` and
      `read_a_report_as_json`. `tests/test_examples.py` runs each as the guide says and checks the lines that make
      its point. It also fails on an example with no expectation, a link to a missing page, or a page the index
      doesn't list.
- [x] `pyproject.toml` ships `docs/*.md` and `agent-metadata/*`. `miri build` writes `_miri.py` and the import
      block in `__init__.py`, and both are committed, as in miri-py and miri-framework.
- [x] A `score` job in `.github/workflows/house-rules.yml` builds with `miri build --verify`, scores with
      `--execute`, and fails on a MUST failure, conformance under 98 or health under 99.8.
- [x] Done when: the wheel scores as miri-py's does. It scores conformance 98 and health 99.8 on both arms,
      with no MUST failure. The one failure is MIRI-PY-045 (no code index), which miri-py also fails.

From here, each step updates the pages its change touches, and H4's README points into `docs/` instead of
repeating it.

#### What H0b settled, and what it found

- MIRI-PY-037 looks for file names that start with `api_reference` and `troubleshooting`
  (`src/miri_py/features/score/engine/implementations/discovery.py:66-80`), so those two names are written with `_`
  where the other pages use `-`.
- miri-py's discovery template, `src/miri_py/templates/discovery_module.py.tmpl`, annotates `get_agent_metadata`
  with a bare `dict`, as the standard's own example does. Strict mypy rejects that in any package `miri build`
  writes it into, house-rules included. `scripts/bare_generic_audit.py:55-61` left changing the template to the
  owner, because it changes every package miri generates. The owner decided on December 23 to change it, in a
  commit of its own, and on December 24 that it uses no `Any`: the module defines its own recursive `JsonValue`
  for type checkers and returns `dict[str, JsonValue]`. That commit regenerates `src/miri_py/_miri.py` and
  miri-framework's copy, and `scripts/untyped_audit.py` and `scripts/raw_json_dict_audit.py` now leave the generated copies out,
  as `bare_generic_audit.py` and `house-rules.toml` already did. house-rules' mypy settings exempt
  `house_rules._miri` from `disallow_any_generics` until its own `_miri.py` is regenerated, and nothing else.
- house-rules sets ruff's `combine-as-imports`, so the import block `miri build` writes passes ruff as written.
  Without it, ruff splits the block into seven imports.
- `check` printed "1 rules". It now says "1 rule".
- Three runner bugs found here were first left to H2 and H3. The owner moved them into H1b on December 24, and
  H1b fixed them:
  - When a rule went one over its ceiling, `check` listed every finding of that rule, so `--format github` marked
    every line, 84 on the miri-py trial, for one new finding. `check --base REF` now marks only the new ones.
  - The edit hook compared counts only, so an edit that added a bare `# ast-grep-ignore` passed it (the count
    fell). It now also blocks on a bare comment HEAD's copy lacks.
  - In a repo with no commit yet, the edit hook had no HEAD to compare with, and treated every finding in the file
    as new. It now exits 0 there.
- In miri itself: after `miri build --output-dir dist`, the "next steps" panel named an older wheel already in
  `dist/` instead of the one just built.

### H1. Draft the rules beside their scripts

- [x] The six shared rules in `house-rules/src/house_rules/rules/`, and `outcome-status-compare` in miri-py's
      `house-rules-local/`, each with valid and invalid cases. Each script's own edge cases become cases: quoted
      annotations, `TypeAlias` values, serializer returns, nested unions.
- [x] `house-rules.toml` in miri-py with `paths`, `exclude` and `[exempt]`, and no ceilings yet.
- [x] A temporary `scripts/house_rules_parity.py` that runs each old script and `house-rules check --format json`,
      and prints the findings each one has that the other lacks, by file and line. It is deleted in H3.
- [x] Done when: the parity script reports no difference for `bare-container-annotation`, `any-in-annotation` and
      `raw-json-dict`, and the hook's shape and `Any` counts agree with their rules. Any difference that remains is
      written down here with its reason before the next step.

#### What H1 built

The six shared rules are in `house-rules/src/house_rules/rules/`, one per file. `manifest.json` lists each at
revision 1: `nested-if-in-loop` at severity `warning`, the other five at `error`. Each rule has its cases in
`house-rules/rule-tests/<id>-test.yml` and a snapshot in `rule-tests/__snapshots__/`. The local rule is
`house-rules-local/rules/outcome-status-compare.yml`, with its cases in `house-rules-local/rule-tests/` and a
`house-rules-local/sgconfig.yml` that runs them. `house-rules.toml` at the root holds `paths`, `exclude`,
`local-rules`, `off` and `[exempt]` (lines 8-38). It records no ceiling, so `house-rules check` fails on every rule
until H2 records them.

`poetry run house-rules rules` gives these counts on miri-py, and `poetry run python scripts/house_rules_parity.py`
sets the first four beside their scripts:

| Rule | Count | Compared with | Result |
|---|---|---|---|
| `bare-container-annotation` | 34 | `bare_generic_audit.py`, 34 | the same 34 lines |
| `any-in-annotation` | 10 | `untyped_audit.py`, 10 | the same 10 annotations, one of them named by another line (below) |
| `raw-json-dict` | 0 | `raw_json_dict_audit.py`, 0 | equal, and equal inside the two exempt modules (below) |
| `isinstance-shape-test` | 109 | the edit hook's shape count, outside its `BOUNDARY` modules | the same count in every file |
| `any-in-annotation`, annotations naming `Any` | 3 | the edit hook's `Any` count | the same count in every file |
| `enum-no-str-alias` | 7 | no script | `src/miri_py/constants/files.py:249-251`, `src/miri_py/features/build/engine.py:40`, `src/miri_py/linter/constants/validation.py:105-107` |
| `nested-if-in-loop` | 3 | a Python AST scan | the same 3, in `src/miri_py/features/score/engine/implementations/`: `_imports.py:244` and `:246`, `_ladder.py:214` |
| `outcome-status-compare` | 0 | T2's table | 5 in the exempt `engine/findings.py`, and 1 listed under its ignore comment |

The shape count was 174 when the table under "The first rules" was drawn. It is 117 in the two trees now, and the
hook's `BOUNDARY` modules (`scripts/claude_hooks.py:49-57`) hold 8 of them, which `[exempt]` leaves out.

The cases of the four rules that replace a script were also run through the script's own functions (`_bare_names`, `_annotations`, `_sites`,
`_findings`), and the count per case agreed, except where listed below.

What still differs, and why:

- One line differs by convention. `untyped_audit.py` names a return annotation by its `def` line
  (`scripts/untyped_audit.py:105`), and the rule names the annotation's own line. The one multi-line signature,
  `_resolve` in `src/miri_py/features/score/engine/probes/discovery_apis.py`, is line 173 to the script and line 175
  to the rule. The rule's line is the one to change, so this is deliberate. The parity script pairs such findings
  under "same annotation, other line" (`scripts/house_rules_parity.py:276`) and doesn't count them as a difference.
- The exempt modules differ the same way. With `ALIAS_HOMES` emptied, the script finds
  `miri-framework/src/miri_framework/json_types.py:37` and `:43`, and
  `src/miri_py/features/score/engine/probes/discovery_apis.py:27` and `:32`. The rule finds the same four, with the quoted `JsonValue` alias at line 28. The
  script names the statement's first line (`scripts/raw_json_dict_audit.py:207`), and the rule the string's line.
- Some cases differ on purpose, and none of them has a site in miri-py. `any-in-annotation` reads `typing.Any`, where the script
  reads bare names only (`scripts/untyped_audit.py:125`), and it leaves `other: object` alone in `__eq__` and
  `__ne__`, as this plan's notes asked. `raw-json-dict` counts `Dict[str, Any]`, which `RAW` lacks
  (`scripts/raw_json_dict_audit.py:43`), and `typing.TypeAlias` and `typing.Dict[...]` records, which the script
  compares as text against `TypeAlias` and `{"dict", "Dict"}` (`scripts/raw_json_dict_audit.py:110`). It doesn't
  count `OrderedDict[str, JsonValue]` or `defaultdict[str, Any]`, which the script's substring match does
  (`scripts/raw_json_dict_audit.py:203`). Each of these is a case in the rule's test file.
- Quoted annotations meet an ast-grep limit. ast-grep doesn't parse inside a string, so `bare-container-annotation`
  reads a quoted annotation with a regex (`bare-container-annotation.yml:45-47`). That closes the miss this plan
  expected, but it counts once per string: `"tuple[dict, list]"` is 1 to the rule and 2 to the script. In the
  other direction, `raw-json-dict` counts each dict and the script each annotation, so `tuple[dict[str, Any],
  dict[str, Any]]` is 2 against 1. Neither shape exists in miri-py. `any-in-annotation` reads no quoted annotation,
  as the script reads none.
- `nested-if-in-loop` stops at a function or class defined inside the loop (`nested-if-in-loop.yml:29-32`),
  which the draft didn't. The count stays 3.

Building it settled these points:

- ast-grep reads every YAML file under a rule folder as a rule, tests included: a test file there stops the scan
  with "Cannot parse rule". The local rule therefore sits in `house-rules-local/rules/`, `local-rules` names that
  folder, and the tests sit beside it. `tests/unit/test_house_rules_local.py` runs the local cases in miri-py's own
  suite, and checks that every local rule has a test file.
- `ast-grep test` doesn't honour `# ast-grep-ignore`, so no rule case can show a comment at work. The runner's own
  tests cover the comment.
- The one comparison T2 left, `ConformanceCheck.failed()`, carries `# ast-grep-ignore: outcome-status-compare`
  (`miri-framework/src/miri_framework/cli/conformance.py:49`). `check --format json` lists it under `suppressed`.
- `[exempt]` for `isinstance-shape-test` also lists `miri-framework/src/miri_framework/documents/**`, the hook's
  `BOUNDARY_FOLDERS`, which the sample file above lacked.
- A regex in a YAML flow mapping has to be quoted. Unquoted, `^(typing\.)?TypeAlias$` broke the rule file, and
  PyYAML refused it. A `has: {field: type}` with no `kind` is no matcher, and ast-grep rejects the rule ("Rule must
  have one positive matcher").
- The examples turn the shipped rules off (`house_rules/examples/__init__.py:9`), so each still shows its one local
  rule. The quickstart's report now lists 7 rules, 1 on. The H0 test that `rules` lists none in a bare repo became
  two: the real package lists the six shipped rules, and an empty one says "no rules".
- The rule folders hold files now, so their `.gitkeep` files are gone, and `rules/.gitkeep` left the wheel's
  package data.
- The user guide gained `docs/rules.md`, which lists each shipped rule, what it finds and how to fix a finding, and
  the index links it. `getting-started.md` now shows `check` on miri-py's two trees with the shipped rules, and
  `local-rules.md` gained "Testing a local rule".

### H1b. Ready for other teams

Added on December 24 (decisions 13 to 16), so the teams waiting for the package can start before miri-py moves its
own gates.

- [x] `check --base REF`: list and mark only the findings REF's copy of their file lacks; the verdict stays.
- [x] The edit hook blocks on a bare `# ast-grep-ignore` that HEAD's copy lacks.
- [x] With no HEAD, the edit hook exits 0, and the Stop hook still runs the whole check.
- [x] `house-rules/README.md` for other teams, short and pointing into `docs/`: install, `house-rules.toml`, the
      three places to call the runner, a local rule, proposing a shared rule, and upgrading. It is the wheel's long
      description.
- [x] The user guide covers `--base` and both hook changes.
- [x] Done when: a scratch git repo outside miri-py installs the package from the folder with pip, records its
      ceilings with `baseline`, passes `check`, marks only a second commit's one new finding with `check --format
      github --base <ref>`, and has its edit hook block a bare comment; the package's tests, ruff, mypy and rule
      tests pass, and the wheel still scores conformance 98 and health 99.8 with no MUST failure. A git-URL install
      of the tag waits for the owner's tag (H4).

#### What H1b built

`--base` lives in `check` (`cli.py`, `check.py`), and the comparison it shares with the edit hook moved into a new
module, `history.py`. Both read a copy with `git show <commit>:./<path>`, scan the copies with the same rules in one
run (`scan.scan_copies`), and call `history.new_findings`. `Report` gained `base` and `new_findings`, so the JSON
keeps every finding under `findings` and adds the new ones beside them; `Report.shown_findings()` is what the text and
GitHub formats list. When a rule is over its ceiling and nothing is new since REF, the report says so in a line of its
own. A REF git can't resolve stops `check` with exit 2 and names `fetch-depth: 0` as the fix.

Building it settled these points:

- Comparing by matched code alone, as the H0 edit hook did, is too coarse for `--base`. `bare-container-annotation`
  matches the bare name, so one more `dict` in a file of `dict`s would have marked every `dict` in the file. The
  comparison now traces each unchanged line through a line diff (`difflib`). A finding is old when the copy has the
  same match on the traced line. A finding on a line the edit wrote is old only when the copy lost a match of the same
  rule and code elsewhere, as moved code does. The edit hook uses the same function, which replaces H0's rule of
  listing every finding whose code HEAD's copy has fewer of.
- The Stop hook was silent in a repo with no commit too: `git diff HEAD` fails there, and the hook read that as
  "git can't say". With no HEAD it now counts every tracked and untracked file as changed, so decision 16 holds.
- The edit hook reads bare comments only in a file ast-grep scanned, as `check` does. ast-grep 0.51.4 gives Markdown
  a language, so a bare comment in a `.md` file under `paths` blocks in both, and one in a `.txt` file in neither.
- The README is the wheel's long description (`readme = "README.md"`), and a package test checks that its links
  reach files in the folder and that it names no other repo and no real remote.
- The scratch install, in a git repo built with `git fast-import`: `pip install <worktree>/house-rules`, `baseline`
  recorded `bare-container-annotation` at 7, `check` passed, and a second commit adding one more bare `dict` failed
  with 8 marks without `--base` and 1 mark (line 13) with `--base base`. The edit hook blocked an edit that put a bare
  comment on a line with two findings, which the earlier hook let through. In a repo with no commit, the edit hook
  exited 0 where the earlier one exited 2, and the Stop hook exited 2 where the earlier one exited 0.
- The package has 100 tests, up from 80. The rebuilt wheel scores conformance 98 and health 99.8 with no MUST
  failure; the one failure is still MIRI-PY-045.

### H2. Switch the gates, one rule per commit

Order: `raw-json-dict` (at 0, the least risk), `any-in-annotation`, `bare-container-annotation`,
`isinstance-shape-test`, `enum-no-str-alias`, `nested-if-in-loop`, then `outcome-status-compare` once T2 has
landed.

- [x] Each commit runs `house-rules baseline <id>`, adds one `house-rules check` line to `make audits` and to
      `ci.yml` (the first commit only), removes the old script's line from both, and deletes the script unless
      something else imports it.
- [x] `bare_generic_audit.py` is deleted last, because `scripts/claude_hooks.py:42` imports from it. H3 deletes it
      with the hook (below).
- [x] CI's step uses `--format github`, which marks the lines in the PR, with `--base origin/<target branch>` on a
      pull request, and a checkout with `fetch-depth: 0` so the target branch is there.
- [x] Done when: `make audits` and CI run `house-rules check` once, and no ast-grep-shaped script is left in
      `scripts/` (from H3, which deletes `bare_generic_audit.py`).

#### What H2 built

`check` fails on a rule that is on and has no ceiling, so the first commit lists the six rules not yet switched under
`off` in `house-rules.toml`. Each later commit takes its rule out of `off` and runs `house-rules baseline <id>`.
`make audits` runs `poetry run house-rules check`. CI's step runs it with `--format github`, and adds `--base
origin/<target>` when `github.base_ref` is set, which is only on a pull request. The checkout fetches full history so
the target branch is there. `tests/unit/test_house_rules_gate.py` checks both lines, the checkout, and that no gate
names a script that is gone.

`scripts/claude_hooks.py` imports `bare_generic_audit.py`, and `.claude/settings.json` runs the hook on every edit
until H3. Deleting the script in H2 would break the hook for the commits between, so commit 3 only takes the script
out of `make audits` and CI, and H3 deletes it with the hook. From commit 3 until H3, the old Stop hook runs
basedpyright and the isinstance audit but no longer the bare-container gate, because it reads its ceilings from the
lines in `make/test.mk`. The edit hook still counts bare containers.

Before each script was deleted, `scripts/house_rules_parity.py` compared it with its rule:

| Commit | Rule | Ceiling | Script removed | Parity |
|---|---|---|---|---|
| 1 | `raw-json-dict` | 0, revision 1 | `raw_json_dict_audit.py` | 0 and 0, equal |
| 2 | `any-in-annotation` | 10, revision 1 | `untyped_audit.py` | 10 and 10, equal; one annotation on another line of the same signature, as H1 found |
| 3 | `bare-container-annotation` | 34, revision 1 | none yet: `bare_generic_audit.py` stays until H3 | 34 and 34, equal |
| 4 | `isinstance-shape-test` | 108, revision 1 | none; only the edit hook counted it | 108 and the hook's 108, equal in every file; 109 when the agent counted, before T3 removed one |
| 5 | `enum-no-str-alias` | 7, revision 1 | none; no script counted it | no script; the same 7 lines H1 listed |
| 6 | `nested-if-in-loop` | 3, revision 1 | none; no script counted it | no script; the same 3 lines H1 listed |
| 7 | `outcome-status-compare` | 0, revision 1 | none; T2's table counted it | no script; 0, with `ConformanceCheck.failed()` listed under its ignore comment |

### H3. Move the Claude hooks to the runner

- [x] `.claude/settings.json` calls `poetry run house-rules hook edit` and `poetry run house-rules hook stop`.
- [x] `stop-also` carries basedpyright and the isinstance audit, which `claude_hooks.py` runs today.
- [x] Delete `scripts/claude_hooks.py` and the parity script.
- [x] Done when: in a real Claude session, an edit that adds a bare `dict` annotation is blocked with the rule's
      message, an edit to a file with old findings is not, and a turn that leaves a gate failing is held once. The
      three cases passed with payloads written by hand (below), and then in a live session on December 24.

#### What H3 built

`.claude/settings.json` runs `poetry run house-rules hook edit` after each Edit, Write or MultiEdit, and `poetry run
house-rules hook stop` at the end of a turn. `house-rules.toml` gained `[hooks] stop-also` with the two gates
`claude_hooks.py` ran beyond the shapes it counted: `poetry run basedpyright` and `poetry run python
scripts/isinstance_audit.py --ceiling 215`. The old hook read that ceiling from `make/test.mk`, and `stop-also`
writes it out, so `tests/unit/test_house_rules_gate.py` fails when `stop-also`, `make audits` and CI hold different
ceilings. The same test checks the two hook commands, and that no hook runs a file under `scripts/`.
`scripts/claude_hooks.py`, `scripts/house_rules_parity.py` and `scripts/bare_generic_audit.py` are deleted.

What changed for an agent:

- The edit hook now counts all seven rules, where the old one counted bare containers, shape tests and `Any`. It
  counts `object` in an annotation too, as the gate does.
- The edit hook reads any file under `paths` that ast-grep scans, Markdown included, where the old one read only
  `.py` files. The Stop hook runs when a file under `paths` changed, untracked files included. The old one ran on
  any changed `.py` file, but basedpyright and the audits read only the two source trees, so no gate is lost.
- When `check` fails, the Stop hook lists every finding of the failing rule, not only the new ones: 35 lines for
  one new bare `dict`. It doesn't compare with HEAD as `check --base` does. That is a change to the runner, so it
  is left for the owner.

The hooks were run as `settings.json` runs them, with `CLAUDE_PROJECT_DIR` set and a payload on stdin. Each source
file was put back afterwards.

| Case | Result |
|---|---|
| Stop, nothing changed | exit 0 |
| Edit to `engine/policy.py`, which holds one bare `dict` at HEAD, adding a comment | exit 0 |
| Edit adding `def _probe(value: dict) -> None` to the same file | exit 2: `bare-container-annotation has 2 findings in this file, 1 at HEAD.`, the new line, and the rule's message |
| Stop with that edit in place | exit 2: `House rules failed:`, then `bare-container-annotation: 35 findings, above the ceiling of 34.` |
| The same Stop with `stop_hook_active` set | exit 0, the same report as a `systemMessage`, ending `(Not blocking twice.)` |
| Stop after an edit that adds `isinstance(value, int)` on an `int` | exit 2: basedpyright's `reportUnnecessaryIsInstance` under `poetry run basedpyright:` |
| Edit adding `def _probe(value: object)` that returns `isinstance(value, dict)`, to the exempt `foreign.py` and to `engine/policy.py` | exit 2 for both on `any-in-annotation` (the `object`), and only `policy.py` also on `isinstance-shape-test` |

In the live session, the hooks ran from `.claude/settings.json` on the session's own edits to `engine/policy.py`, which
holds one bare `dict` at HEAD. A comment-only edit passed. An edit adding `def _live_hook_probe(value: dict) -> None`
was blocked with `bare-container-annotation has 2 findings in this file, 1 at HEAD.`, line 186 and the rule's message.
Ending the turn with that edit in place held it once with `bare-container-annotation: 35 findings, above the ceiling
of 34.`, after listing all 35 findings. The file was then restored to match HEAD.

### H4. First release

The README moved into H1b. Decision 13 moved the tag to follow H1b, and decision 17 moved it back after H3, so the
teams start on a package miri-py already runs on.

- [x] `house-rules/README.md` for other teams (built in H1b).
- [x] The owner tags `house-rules-v0.1.0` on the commit where H3 is green (`7f24883`).
- [ ] Done when: a scratch repo outside miri-py installs the tag with Poetry and `house-rules check` runs in it.

### H4b. house-rules 0.1.1

**Status, December 25, 2026**: prepared on `feat/house-rules-0.1.1` from `b32ccf0`, with no tag. The owner approved
each change below, and tags `house-rules-v0.1.1` once the branch is merged.

- [x] `any-in-annotation` leaves a plain `object` alone in three more places where Python fixes the type: `*args`
      and `**kwargs` under any name, and the value an enum's `_missing_` is handed. `Any` there is still a finding,
      and so are `object | None` and `value: object` in any other method.
- [x] `any-in-annotation` leaves a plain `object` alone in the input and return of a Pydantic `field_validator` or
      `model_validator` with `mode="before"`, by name or as `pydantic.field_validator`. Any other mode, or none,
      is still read, and so is a function defined inside the validator.
- [x] `house-rules check --all` lists every finding that counts, sorted by file and line: the set `check --format
      json` holds under `findings`. The Stop hook lists only the findings of a failing rule that HEAD lacks.
- [x] `docs/rules.md` is rendered from the rule files and the rule tests by `scripts/rule_docs.py`, and a test fails
      when the committed page differs. `make house-rules-docs` renders it from miri-py's root.
- [x] The version moves to 0.1.1, with `house-rules/CHANGELOG.md`, the lock's one line, the install lines in the
      README and the guide, and the `_miri.py` that `miri build` now writes.

#### What H4b built

The narrower rule finds less, which the Versioning table calls a patch with the revision unchanged. Its revision stays
at 1, so no consumer's ceiling goes stale: a repo whose count falls gets the usual note to lower its ceiling. On
miri-py the count stays at 10, because none of its 10 findings is in one of the three places.

The validator skip has the same standing. It reads the decorator's text, so it needs `mode="before"` written in the
call, across lines or with single quotes. The team that asked for it had ten `value: object -> object` validators.
miri-py's validators take real types, so its count stays at 10 here too.

`--all` changes only the text. Without it, a passing check lists no finding, and a team had to read `--format json`
to see what its ceilings held. With it, the text lists every finding that counts, in place of the failing rules' list.
The GitHub annotations and the JSON stay as they were. `--all` and `--base` are a mutually exclusive pair, because one
lists every finding and the other only the new ones. On miri-py, `check --all` lists 162 findings.

The Stop hook change was small enough to make here. H3 left it to the owner: one new bare `dict` made the hook list
all 35 findings of `bare-container-annotation`. The hook now compares the failing rules' findings with HEAD through
`history.new_since`, the function `check --base` uses, and lists the new ones with a line that names `check --all`.
With no HEAD, or if the comparison's scan fails, it lists them all, as before.

The rules page had its own copy of what each rule finds and why, and the copy could drift from the rule. Each rule's
YAML now holds that text under `metadata`: `finds` and `why-short` for the page's table, `details` for what the rule
flags, and `why` for the bug it stops. Its `note` became the page's "To fix a finding", so the fix an editor shows on
a finding and the page's fix are one text. ast-grep 0.51.4 accepts any field under `metadata`: `ast-grep test` still
passes, and `house-rules check` counts the same 162 findings on miri-py.

`scripts/rule_docs.py` renders the page. It reads, for each rule in `manifest.json`'s order, the manifest's severity
and revision, the rule's message, note and metadata, and the rule's tests from the folder `sgconfig.yml`'s
`testConfigs` names. Every `invalid` case is shown as flagged and every `valid` case as left alone, under the comment
written above it in the test file. Five test comments named the scripts the rules replaced, and now say what the
case shows. Four cases gained a comment of their own, and two comments were widened to cover the cases under them.
The manifest lists the rules in the page's order. The runner sorts them by id, so its output doesn't change.

The script is a development tool, not part of the runner: it needs PyYAML, which the package's `dev` extra has and
the wheel's runner doesn't. It is linted and type-checked with the package, and the tests import it. `load_rule_page`
builds the content as frozen dataclasses (`RulePage`, `RuleDoc`, `Example`), and `render_markdown` writes it. HTML
pages for a static site would be one more function over the same `RulePage`. The Markdown fields would go through a
Markdown converter, and the examples into code blocks.

`tests/test_rule_docs.py` compares the committed page with a fresh render. A one-word edit to a rule's `why` made it
fail with the command to run, and the render made it pass. It also checks that each table link lands on its rule's
section and that the examples carry their comments. The anchors the site and the table use are the rule ids and
`when-a-rule-changes`, as before.

The release prep follows H4's: the version is `house-rules/pyproject.toml`'s alone, because the runner reads it from
the installed metadata. `poetry lock` in miri-py's root changed one line, the house-rules version. The package had no
changelog, so `house-rules/CHANGELOG.md` starts with 0.1.1 and a summary of 0.1.0, and the README's Upgrade section
links it. `upgrading.md` holds no notes per version, so it is unchanged. The agent-metadata `miri build` writes is
gitignored and built in CI. The build also rewrites `_miri.py` from miri's current template, which types
`get_agent_metadata()` with a JSON alias of its own. The committed copy is that output now, and the mypy override it
needed, which H0b said would go once the template moved, is gone. The wheel `miri build` makes scores conformance 98
and health 99.8 with no MUST failure, as 0.1.0 does; the one failure is still MIRI-PY-045.

No ceiling in miri-py's `house-rules.toml` changes. Every rule keeps its count, because neither narrowing removes one
of miri-py's findings, and every revision stays at 1.

### H4c. A page and a drawing per rule (house-rules 0.1.1)

**Status, December 25, 2026**: on `feat/house-rules-0.1.1-docs`, after H4b's commit `b84d9c6`, which moved H4b's work
onto this branch. The owner asked for one page per rule, with examples, why it exists and a drawing of the call path,
all from the rule file as the one source. Same release, no tag yet.

- [x] `docs/rules.md` becomes the index: one table row per rule, linked to the rule's own page.
- [x] `docs/rules/<id>.md` per rule: the message, why it's a rule, the drawing, what it finds with its tests as the
      flagged and left-alone examples, how to fix a finding, and what to do when a finding is deliberate.
- [x] `docs/rules/<id>.svg` per rule, drawn by `scripts/rule_diagram.py` from the rule's `metadata.diagram`: the line
      the rule flags (amber), the calls and returns the value travels, where it breaks (red) and the fix (green).
- [x] Tests: the pages and drawings are fresh, a page no rule renders is stale, every index link and page link
      lands, and each drawing's amber code is flagged by its rule while its green code isn't.
- [x] The wheel ships `docs/rules/*.md` and `*.svg`, and the neutral-text test reads them.
- [x] miri-py's site serves the folder through the symlink `docs/house-rules/rules`, with one nav entry per rule.
- [x] `house-rules rules <id>` prints the rule's page from the installed wheel, and a failing `check` points there.
- [x] A repo's own rules go in a committed `.house-rules/` (`rules/`, `rule-tests/`, `sgconfig.yml`), and
      `house-rules.toml` stays at the root with an explicit `local-rules = [".house-rules/rules"]`. `config` writes
      into `.house-rules/build/`, which ignores itself, and removes what 0.1.0 wrote into `.house-rules/` itself;
      `check` notes those files while they remain. miri-py's rules moved there from `house-rules-local/`.

#### What H4c built

The renderer is three modules in `scripts/`. `rule_docs.py` reads the files and writes or checks every output,
`rule_pages.py` holds the content model and writes the Markdown, and `rule_diagram.py` lays out and draws the SVG.
The imports run one way, from the drawing to the pages to the reader. A drawing is text, so the freshness test
compares it like a page, and a line of code too long for its box stops the render. Six diagrams follow the bug each
rule's `why` describes, and each was traced by hand: an `Any` config read with a misspelled key, a bare `dict` holding
`"41"`, a `.get("mail")` that returns `None`, a hand-walked document that misses a nested port, a typo accepted by a
function widened to `str`, and a line added one indent too far out.

On the site, the stub pages include the wheel's guide, but a rule's page needs its drawing beside it, so
`docs/house-rules/rules` is a link to the wheel's `docs/rules/` folder. The site then serves the pages and drawings
from the one source, and `mkdocs build --strict` resolves every link in them.

`house-rules rules <id>` prints a shipped rule's page from `docs/rules/<id>.md` in the installed package, without its
generated comment, then the paths of the page and its drawing. It reads no settings for a shipped rule, so an agent
can run it outside a repo. A local rule has no page, so the command prints its YAML file, found in the rule folders.
An id must be a plain name (`RULE_ID_PATTERN`), so `../x` is refused before any file is read. The rule listing ends
with a line that names the command, and the message for a rule above its ceiling names it too, which reaches the text
report, the JSON's `problems` and the Stop hook alike.

The layout went through a fresh-agent falsify pass before it was built. The first plan moved `house-rules.toml` into
`.house-rules/config.toml`, defaulted `local-rules` to `.house-rules/rules/`, and called itself a copy of arghos's
`.panel/`. The pass refuted the last claim: consuming repos ignore `.panel/` whole, and arghos lets its root settings
file win. It also showed that an implicit default turns a missing rules folder from exit 2 into a pass, and that
0.1.0 left a generated `sgconfig.yml` with absolute paths exactly where the plan put a committed one. So the config
stays at the root, as ruff, ast-grep and pre-commit keep theirs, and the `local-rules` line stays explicit. The
leftovers are removed only on their exact 0.1.0 text, and the new `build/.gitignore` opens with a header naming
house-rules, as ruff's, pytest's and mypy's caches do, so a later version can recognise it.

Reviewed: 2026-12-25, fresh-agent /falsify. Confirmed claims 1, 3 and 6 (with gaps); 2, 4, 5 and 7 partly correct;
refuted 8 (.panel is ignored, root settings win). Added: stale 0.1.0 sgconfig.yml cleanup, explicit local-rules,
keeping house-rules.toml at the root. Left for a later fix: rules in subfolders of a rule folder, and ast-grep's
`utils/`, which house-rules' merged config doesn't list.

### H4d. Two state rules (house-rules 0.2.0)

**Status, December 26, 2026**: on `feat/house-rules-0.2.0`, from `09a3fb8`. Another team's audit asks whether a
state enum owns its moves: the holder changes its state through named transitions, and everyone else asks it a
question. About half of that audit is syntax that ast-grep can see without the team's lifecycle kit. The owner
approved two shipped rules for it on December 26. Both are warnings, because Python has no types at match time: a
field named `status`, `state` or `phase` is usually an enum, but not always.

- [x] `record-spill` skips a pair whose two fields are both pathlib path parts (`e97c8d2`). Wayfinder reported
      `make_archive(..., root_dir=out.parent, base_dir=out.name)` as its one false alarm.
- [x] `state-compare`: a `status`, `state` or `phase` read off any owner but `self` or `cls`, compared with an enum
      member (`is`, `is not`, `==`, `!=`, either side), tested for membership in a literal set, tuple or list of
      members, or used as the subject of a `match`. The fix is a predicate on the holder or the enum. A holder
      asking itself (`self.status is ...`) is where that predicate lives, so it doesn't count. miri-py: 8, all in
      `reporting/` and `integration/triggers.py`.
- [x] `state-write`: the same fields set from outside the holder: `x.status = ...`, `object.__setattr__(x,
      "status", ...)`, `setattr(x, "status", ...)`, `replace(x, status=...)` and `x.model_copy(update={"status":
      ...})`. A holder copying itself (`self.model_copy(...)`, `replace(self, ...)`) is its transition, so it doesn't
      count. miri-py: 0, so its ceiling holds at 0.
- [x] Each rule has a page and a drawing, tests for every form above, and a manifest entry.
- [x] miri-py keeps its local `outcome-status-compare`. Retiring it was the first plan, but it is miri-py's only
      local rule: its removal would take the `local-rules` folder, its `sgconfig.yml`, the local-rules test and the
      repo's working example of a local rule with it. It also sees one case `state-compare` doesn't, a bare name
      compared with `OutcomeStatus`. Both rules hold at 0, so the overlap costs nothing.
- [x] Version 0.2.0: two new rules are a minor release (`upgrading.md`). The changelog, the install pins and the
      generated index move with it, and every repo runs `house-rules baseline` for each new rule.
- [x] Not in the wheel: the lifecycle kit's own breaches (a holder built mid-life outside its restore, a guard in
      `__setattr__` that tests the type before the field name) belong in that team's local rules. A save that picks
      its own fields and a branch that forgets a state are left to review, since no pattern can see them.

### H5. Pilot in one other repo

- [ ] One team adopts the tag on one repo with the rules at zero there, turning off the rest, as the proposal's
      pilot suggests. Nothing of theirs is removed.
- [ ] Review after two weeks: false alarms, missed cases, time added, and how easy new rules were to write.
- [ ] Done when: the review is written up, and the team has decided which of its own checks to move.

## How another team adopts it

1. Add the dependency to the dev group. miri-py is public, so no access is needed. In a Poetry project (wayfinder):
   `house-rules = {git = "https://github.com/miri-whl/miri-py.git", tag = "house-rules-v0.1.0", subdirectory = "house-rules"}`.
   In a setuptools project installed with pip (arghos), in the `dev` extra:
   `"house-rules @ git+https://github.com/miri-whl/miri-py.git@house-rules-v0.1.0#subdirectory=house-rules"`.
   Add it in its own PR at a quiet moment, because `poetry install` downgrades anything newer than the lock.
2. Run `house-rules baseline` and commit `house-rules.toml`. Every shipped rule starts at today's count.
3. Call `house-rules check` from a local pre-commit hook and from CI. In CI use `--format github`, and on a pull
   request `--base origin/<target branch>`, with a checkout that fetches the target branch (`fetch-depth: 0`).
4. Add `house-rules hook edit` (PostToolUse, matcher `Edit|Write|MultiEdit`) and `house-rules hook stop` (Stop) to
   `.claude/settings.json`.
5. Optionally run `house-rules config` and point the editor's ast-grep extension at `.house-rules/sgconfig.yml`.
6. Put rules that only make sense in this repo in a local directory listed under `local-rules`.

What it costs:

- A pinned dependency on `ast-grep-cli` of about 9 MB on Linux. There is no musllinux wheel, so an Alpine image
  would build ast-grep from source with Rust.
- The wheel also installs a command called `sg`. On Linux that name belongs to the shadow-utils `sg` command, and
  a virtualenv on `PATH` hides it. The runner calls `ast-grep` by that name only.
- Python 3.11 or later.
- A second ignore comment. `# ast-grep-ignore: <id>` sits beside `# noqa` and `# type: ignore`, and a check that
  counts suppressions (the proposal mentions one) has to learn it. `check` rejects the bare form, which would hide
  every rule on its line.
- Upgrades that add or change a rule need a baseline PR before CI passes again.

## Done when

- Every ast-grep-shaped gate in miri-py runs through `house-rules check`, and the scripts it replaced are deleted.
- The Claude hooks in miri-py are the runner's, and `scripts/claude_hooks.py` is gone.
- `house-rules-v0.1.0` is tagged, and one other repo runs it in CI.

## Open

- Some of the December 23 trial's 16 rules could join the shared set, starting with the five that matched
  their checkers.
- The folder could move to its own repo if arghos or wayfinder start changing rules often. `git subtree split`
  keeps its history. Until then, access to the rules comes with access to all of miri-py.
- The wheel ships MIRI agent-metadata since H0b. It could also describe each rule (its id, message, what it
  replaced and how to fix a finding) once H1 adds rules; nothing is decided on that part.
