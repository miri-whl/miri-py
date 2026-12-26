<img src="../../assets/miri-red.png" alt="miri" width="120">

# House rules: what they check, how they run, and why

**Status: a description of what runs today.** Measured on miri-py `50d03fd` with house-rules 0.1.0 on December 24, 2026. That release pins ast-grep 0.51.4. Each count below comes from running `house-rules rules` on that commit. A
[PDF](explained.pdf) of this page has the same content and figures.

This paper is for engineers who work in miri-py, and for anyone deciding whether to adopt house-rules in another
Python repo. It names the tools that enforce the house rules and shows where each one runs between an edit and a
merge. It also gives the bug each rule is there to stop. The reference pages that ship in the wheel cover every flag and key; this page
covers the reasons.

## Contents

- [1. Summary](#1-summary)
- [2. The tools, and what each one owns](#2-the-tools-and-what-each-one-owns)
- [3. What a rule looks like](#3-what-a-rule-looks-like)
- [4. The rules, and the bug each one stops](#4-the-rules-and-the-bug-each-one-stops)
- [5. The life cycle: from an edit to a merge](#5-the-life-cycle-from-an-edit-to-a-merge)
- [6. Inside one check](#6-inside-one-check)
- [7. Ceilings, revisions and the ratchet](#7-ceilings-revisions-and-the-ratchet)
- [8. What the rules can't see](#8-what-the-rules-cant-see)
- [9. Adopting it in another repo](#9-adopting-it-in-another-repo)
- [10. How the numbers were produced](#10-how-the-numbers-were-produced)

## 1. Summary

A house rule is a rule about what this codebase's code looks like, one that no standard linter has, such as "don't
annotate a parameter as a bare `dict`". Each rule is one short YAML file that ast-grep reads, and each file has a
test file beside it. house-rules is the small runner around ast-grep that turns those files into a gate.

With that runner, a repo can adopt a rule it already breaks. The runner counts what each rule finds and records
today's count as the rule's ceiling in `house-rules.toml`. From then on the count may fall but never rise: new code
obeys the rule while old code is fixed at its own pace. When a count falls, the ceiling comes down with it.

The same rule files run in four places: after each edit Claude Code makes, when Claude Code ends a turn, in
`make audits` before a push, and in CI on every pull request. One command, `house-rules check`, gives the same
verdict in all of them. That command sits beside Ruff, mypy and basedpyright and replaces none of them. Its rules
cover what those tools pass in silence.

## 2. The tools, and what each one owns

![ast-grep matches YAML patterns on a syntax tree; house-rules adds ceilings, revisions, scope, the ignore-comment policy, --base and the Claude hooks; it runs in the Claude Code hooks, make audits and GitHub Actions, beside Ruff, mypy and basedpyright](explained/3-tools.svg)

| Tool | What it does here | Why this tool |
|---|---|---|
| **ast-grep** | Parses each Python file into a syntax tree and reports every match of each rule's pattern, as JSON | A pattern matches code by its structure. It skips comments and strings and ignores line breaks, which grep can't. A rule is a YAML file, so writing one takes minutes |
| **house-rules** | Runs ast-grep with the shipped and local rules, counts the findings per rule and judges each count against its ceiling | ast-grep has no idea of a baseline, a revision or a pull request's base. The runner adds those and nothing else |
| **Claude Code hooks** | `house-rules hook edit` after each edit, `house-rules hook stop` at the end of each turn | Claude Code hears about a new finding while the edit is fresh and fixes it in the same turn |
| **`make audits`** | Runs `house-rules check` first, then the repo's other audit gates, at CI's ceilings | A person sees CI's verdict before pushing |
| **GitHub Actions** | Runs `house-rules check --format github`, with `--base` on a pull request | It is the gate a local run can't skip, and it marks the new lines in the pull request |
| **Ruff, mypy, basedpyright** | Unchanged | They own style, imports and type errors. The house rules cover patterns they accept without a word |

Two other homes for these rules were weighed and left out. Ruff was ruled out first because it has no interface for third-party rules. The second was a Python script per rule, which is how miri-py worked before house-rules: each
audit had its own script, with its own parser, its own ceiling and its own copy in the Claude hook. Moving the gates
onto house-rules deleted five such scripts (`raw_json_dict_audit.py`, `untyped_audit.py`, `bare_generic_audit.py`,
`claude_hooks.py` and `house_rules_parity.py`), and `tests/unit/test_house_rules_gate.py` fails if any of them comes
back.

## 3. What a rule looks like

This is the whole of `enum-no-str-alias`, from the wheel's `rules/` folder, with its header comment left out:

```yaml
id: enum-no-str-alias
language: python
severity: error
message: A str constant set to an enum member drops the enum's type; use the member itself.
note: |
  Import the enum and use `ProjectDirectory.DOCS` where the constant was
  used. If a plain string is needed at a boundary, convert it there.
metadata:
  revision: 1
rule:
  pattern: '$NAME: $TYPE = $ENUM.$MEMBER'
constraints:
  TYPE:
    regex: ^((typing\.)?Final\[str\]|str)$
  ENUM:
    regex: ^[A-Z]\w*[a-z]\w*$
  MEMBER:
    regex: ^[A-Z][A-Z0-9_]*$
```

A name that starts with `$` matches any code in that position, and `constraints` narrow what each may be. Every
rule has a test file in `rule-tests/` with code it must accept and code it must flag. Here is part of this one:

```yaml
id: enum-no-str-alias
valid:
  - "OPEN: Final[str] = ALARM_STATUS.OPEN"     # all caps: a constant, not an enum
  - "DEFAULT: Final[Color] = Color.RED"        # the member, typed as the enum
  - "NAME: Final[str] = Color.RED.value"       # a different shape, and not this rule's
invalid:
  - "DIR_DOCS: Final[str] = ProjectDirectory.DOCS"
  - "NAME: str = Color.RED"
```

The `metadata.revision` field is the rule's version, and section 7 explains why each rule carries one.

## 4. The rules, and the bug each one stops

house-rules 0.1.0 ships six rules for Python, and miri-py adds one of its own. Each exists because a type checker
reports success on the code it flags. The table gives each rule's short reason, and the sections after it give the
failure the rule prevents.

| Rule | It finds | The bug it stops | miri-py today |
|---|---|---|---|
| `bare-container-annotation` | `-> dict`, `x: list` | Contents typed as `Any` while the annotation looks typed | 34, ceiling 34 |
| `any-in-annotation` | `Any` or `object` in an annotation | Type checking switched off for that value and everything it reaches | 10, ceiling 10 |
| `raw-json-dict` | `dict[str, Any]` and str-keyed scalar dicts | A record whose field names are strings nobody checks | 0, ceiling 0 |
| `isinstance-shape-test` | `isinstance(x, dict)` or `list` | Raw data walked by hand, so a bad document fails deep inside | 108, ceiling 108 |
| `enum-no-str-alias` | `X: Final[str] = SomeEnum.MEMBER` | The enum's value spills out as a plain string | 7, ceiling 7 |
| `nested-if-in-loop` (warning) | An `if` three deep inside a loop | Logic whose conditions a reader can't hold at once | 3, ceiling 3 |
| `outcome-status-compare` (local) | `status == OutcomeStatus.PASSED` | A second, drifting copy of what an outcome already answers | 0, ceiling 0 |

### bare-container-annotation

A bare `dict` or `list` in an annotation means its contents are `Any`. With contents typed `Any`, mypy and
basedpyright accept any key, any value and any call on what comes out, and they report success. The mistake they
let through, a misspelled key or a wrong element type, surfaces at run time, often in a caller far from the cause.
All the while the annotation looks typed in review. That is what makes it worse than none. miri-py's type sweep has taken
this rule's count from 39 to 34.

```python
def load(path: Path) -> dict:            # finding: what does it hold?
def load(path: Path) -> dict[str, int]:  # fine
```

### any-in-annotation

`Any` turns type checking off for one value and for everything that value flows into. Because `Any` raises no type
error, the type checker's error count never moves while it spreads, and a ceiling on type errors can't catch it.
`object` fails in the opposite direction: as a parameter it accepts anything a caller passes, and as a return it
forces every caller to narrow it with `isinstance` or a cast. Either way the author didn't decide what the value is.
The rule leaves `object` alone only where Python fixes it: `other` in `__eq__` and `__ne__`, `*args` and
`**kwargs`, the value an enum's `_missing_` is handed, and the signature of a Pydantic validator with
`mode="before"`.

### raw-json-dict

`dict[str, Any]` is a record whose field names are strings and whose values nobody checks. In such a record a
misspelled key reads as missing (`.get` returns `None`) instead of failing, and a renamed field breaks every reader
with no error from the type checker. Nothing in the code says what the record holds. A model fixes all three: it
names each field once, validates the data where it enters, and lets the type checker follow every field from there.
Some data really is a mapping, such as serialised output or a foreign document. For that case the repo declares one
named alias in one module and imports it everywhere else. miri-py holds this rule at zero.

### isinstance-shape-test

`isinstance(x, dict)` is the sign of code that walks raw data by hand, deciding the data's shape again at each place
it reads it. Every such reader handles a malformed document in its own way: one raises a `KeyError` deep in a call
stack, and another takes the `else` branch and returns the wrong answer without a word. Validating once where the data enters (for example with Pydantic's `model_validate`) leaves one place that fails with a clear message. The modules where foreign
data enters are exempt, because testing a raw value's shape is their job.

### enum-no-str-alias

A constant such as `DIR_DOCS: Final[str] = ProjectDirectory.DOCS` keeps the value and drops the type. To the type
checker that constant is now a string like any other, and the enum's value has spilled out into plain-string code:

- A function that should take a `ProjectDirectory` gets widened to `str` so it can take the constant. From then on
  it accepts any string, including a misspelled one, with no error.
- A comparison such as `name == DIR_DOCS` is a string comparison. A wrong literal on the other side compares
  `False` and raises nothing.
- A `match` over the value can't be checked for missing cases, because the checker no longer knows the set of
  values.
- A search for `ProjectDirectory.DOCS` misses every use of the copy, so a rename or a removal leaves them behind.

Using the member itself keeps all four checked. Where a plain string is needed, at a file name or a JSON field,
the code converts the member at that boundary.

### nested-if-in-loop

Three `if` statements deep inside a loop hide which condition guards which line. To know when the innermost line
runs, a reader has to hold every enclosing condition in mind at once. That is where flawed logic gets in: a later
edit that adds a line one indent too far out, or attaches an `else` to the wrong level, changes behaviour without
any error, and the diff still looks right in review. Guard clauses (`if not item.ready: continue`) remove the
nesting. They state each condition once, keep the work at one depth, and leave every skipped case in view. Because
the rule can't tell a guard from real branching, it is a warning held at a ceiling, and miri-py has 3 left.

```python
for item in items:
    if item.ready:
        if item.valid:
            if item.approved:   # finding
                handle(item)

for item in items:              # the same logic, flat
    if not (item.ready and item.valid and item.approved):
        continue
    handle(item)
```

### outcome-status-compare (miri-py's own rule)

A check's outcome in miri answers `passed`, `failed` and `skipped` itself. Code that compares the status with
`OutcomeStatus` instead builds a second answer to the same question. When the outcome's meaning changes (a new
status, or a skipped check that should count as passed), the copy goes on answering the old way. The rule lives in
miri-py's `house-rules-local/rules/`. It also shows how a repo adds a rule only it needs: same format, same runner,
same ceiling.

## 5. The life cycle: from an edit to a merge

![Five steps from an edit to a merge: the edit hook, the Stop hook and make audits on the developer's machine, then on GitHub the pull request check with --base and the baseline that lowers a ceiling, running from earliest and forgiving to latest and strict](explained/1-lifecycle.svg)

The same rule files run at every step. The early steps are fast and talk to Claude Code, while the later steps are
slower and can't be skipped.

| Step | Command | What it compares | When it blocks |
|---|---|---|---|
| 1. An edit lands | `house-rules hook edit` | The edited file now against the same file at `HEAD` | A rule's count in that file went up, or the edit added a bare `# ast-grep-ignore` |
| 2. A turn ends | `house-rules hook stop` | Every count against its ceiling, then each `stop-also` command | Once per failure: the turn goes on so Claude Code can fix it, and a second failure in a row lets it end |
| 3. Before a push | `make audits` | Every count against its ceiling, then the other audits | Exit 1 stops the make target |
| 4. A pull request | `house-rules check --format github --base origin/main` | The same counts. `--base` only narrows which findings are marked | Exit 1 fails the job |
| 5. A count fell | `house-rules baseline <rule>` | Writes today's count and revision as the new ceiling | Never. `check` prints the line to run |

The edit hook compares a file with its own `HEAD` copy because that is the only fair comparison mid-edit. A file
with 12 old findings that gains a 13th is blocked, and a file whose old findings stay put is left alone. Findings
the file already had never block the edit.

The two hooks exit 0 on anything they can't judge: input that isn't the hook's JSON, a settings file that doesn't
read, git unable to say what changed. A hook that blocked on its own errors would stop work for no reason. CI
doesn't give way: an error there is exit 2 and a red job.

`--base` exists for pull requests with history. When a rule goes one over its ceiling, every one of its findings
counts, and without `--base` CI would mark dozens of old lines for one new one. With `--base origin/main`, the
runner scans `main`'s copy of each affected file, traces unchanged lines across the diff, and marks only the
findings `main` lacks. That narrows the marks and leaves the pass or fail as it was. For the runner to read `main`'s
copy, the CI checkout fetches full history.

In miri-py, `.claude/settings.json` wires steps 1 and 2. The `stop-also` list in `house-rules.toml` adds basedpyright and the isinstance audit to step 2, and either one failing holds the turn once too.

## 6. Inside one check

![One check reads house-rules.toml, builds the rule set, runs one ast-grep scan, sorts out exempt and ignored findings, and compares each rule's count and revision with its ceiling to reach one of four verdicts: no ceiling, revision changed, over, or at or under](explained/2-one-check.svg)

One `house-rules check` does six things, in this order:

1. **Reads `house-rules.toml`** from the repo root: `paths` to scan, `exclude` globs, `local-rules` folders, rules
   that are `off`, `[exempt]` files per rule, and `[ceilings]`.
2. **Builds the rule set**: the wheel's shipped rules plus each local folder, minus the rules turned off.
3. **Runs ast-grep once** over every path, with a temporary config that lists the rule folders, and reads its JSON.
   A bare `ast-grep scan` sees none of the repo's scope settings, which is why its counts run higher.
4. **Sorts the findings.** A finding in a file `[exempt]` lists for that rule doesn't count. A finding under
   `# ast-grep-ignore: <rule id>` is listed as suppressed and doesn't count. A bare `# ast-grep-ignore` hides every rule
   on its line. It fails the check on its own, so nobody can lower a count by hiding everything.
5. **Judges each rule** against its ceiling. Four verdicts are possible, in Figure 2's order: no ceiling, a changed
   revision, over the ceiling, or at or under it. Only the last passes.
6. **Writes the report** as text for people, as GitHub annotations for CI, or as JSON. `check --format json` lists
   exactly what was counted, in `findings`, and what an ignore comment hid, in `suppressed`.

## 7. Ceilings, revisions and the ratchet

A ceiling is two numbers per rule, both written by `house-rules baseline`:

```toml
[ceilings]
bare-container-annotation = { count = 34, revision = 1 }
nested-if-in-loop = { count = 3, revision = 1 }
```

The **count** is what makes the ratchet. A rule's count may stay at its ceiling or fall below it. When it falls, `check`
still passes and prints the command that lowers the ceiling, and the lower number goes in with the same pull
request. A count that rises fails, whatever the rule's severity. So a repo can adopt a rule with hundreds of old
findings on day one, and the number only goes one way.

The **revision** keeps an upgrade honest. A house-rules release that makes a rule find more raises that rule's
revision. The repo's ceiling still carries the old revision. `check` sees the mismatch, fails and names the command
to re-baseline. That re-baseline goes in its own pull request together with the version change that caused the new
count. Without the revision, a wider rule would fail every open pull request at once, with no record of why.

| Release changes | Version | Revision | What the repo sees |
|---|---|---|---|
| A new rule | minor | 1 | `check` fails: no ceiling yet |
| A rule finds more | minor | +1 | `check` fails: re-baseline |
| A rule finds less (a false alarm fixed) | patch | unchanged | `check` passes and says to lower the ceiling |
| A new message, note or test | patch | unchanged | Nothing |

A repo pins house-rules to a tag, never to a branch. A rule then can't change between two runs with no pull request
to show why.

## 8. What the rules can't see

ast-grep reads syntax, and that sets the limits. Each rule's page in the wheel says where its own edges are.

| Limit | What it means here |
|---|---|
| No types | `enum-no-str-alias` knows an enum only by its name: CamelCase with at least one lowercase letter. An enum named in all caps slips past. A CamelCase class that isn't an enum would be flagged |
| No meaning | `nested-if-in-loop` can't tell a guard from a real decision. That is why it is a warning held at a ceiling |
| Quoted annotations | ast-grep reads `"dict"` as a string. `bare-container-annotation` and `raw-json-dict` read inside quoted annotations on purpose. `any-in-annotation` doesn't |
| One file at a time | A rule sees one file. A rule that needs another file's facts belongs in a type checker or a test |
| Hooks give way | The two Claude Code hooks exit 0 on their own errors. Only CI is a gate that an error can't get past |

A rule that would need any of these belongs in mypy, basedpyright, a test or an import contract, and the house
rules don't try to grow into them.

## 9. Adopting it in another repo

The runner and its rules ship as one wheel, `house_rules-0.1.0-py3-none-any.whl`. Adopting that wheel takes five
steps, and each is its own small change:

1. **Install it**, pinned to the release tag:
   `house-rules @ git+https://github.com/miri-whl/miri-py.git@house-rules-v0.1.0#subdirectory=house-rules`.
2. **Write `house-rules.toml`** with the repo's `paths`, and `exclude` for generated code.
3. **Record today's counts** with `house-rules baseline`. Commit `house-rules.toml` alone. The reviewer then
   sees the starting point.
4. **Gate it in CI**: `house-rules check --format github`, with `--base origin/<target branch>` on pull requests and
   a checkout that fetches full history.
5. **Add the Claude Code hooks**, if the repo uses Claude Code: `house-rules hook edit` on `PostToolUse` for
   `Edit|Write|MultiEdit`, and `house-rules hook stop` on `Stop`.

Then fix findings at whatever pace suits the repo, and lower each ceiling as its count falls. To see what is
counted, run `house-rules check --all`, or `house-rules check --format json` and read `findings`. A repo that needs
a rule of its own writes it under `local-rules` in the same format.

## 10. How the numbers were produced

The counts in section 4 come from `poetry run house-rules rules` on miri-py `50d03fd`. The run used house-rules 0.1.0 and ast-grep 0.51.4 on December 24, 2026. The figure of 39 for `bare-container-annotation` before the type sweep is the
count recorded in `.github/workflows/ci.yml` for December 23, 2026. The five deleted scripts in section 2
are the ones `tests/unit/test_house_rules_gate.py` lists in `REPLACED_SCRIPTS`. Section 3 copies the rule from
`house-rules/src/house_rules/rules/enum-no-str-alias.yml` and its test from
`house-rules/rule-tests/enum-no-str-alias-test.yml`. Those copies leave some cases and comments out. All counts move as the code does, and `house-rules rules` gives
today's.
