# Dead constants — archived 2026-09-12

**344 constants** across both constants packages, moved rather than
deleted.

| package | before | after | removed |
|---|---:|---:|---:|
| `miri_py/constants/` | 325 | 92 | **233** |
| `miri_py/linter/constants/` | 166 | 55 | **111** |

A re-sweep afterwards finds **zero** dead in either.

## How this started

One duplicated name. `'CRITICAL'` was spelled in five modules, which
looked like a severity vocabulary that had drifted — the shape that had
already produced real defects here (the layer names, the support
statuses, `installed_package`).

It had not drifted. Two of the five are correctly separate:
`Severity.CRITICAL` in `linter/checks/models.py` is uppercase because
the committee's check definitions are, and `ChangeSeverity.CRITICAL` in
the migration builder is lowercase because `migration-guide-v1.json`
says so. The health profiles key on the string and are pinned to the
enum by a test — verified by misspelling one key, which fails two tests
by name.

The other three — `SEVERITY_CRITICAL`, `RULE_SEVERITY_CRITICAL`,
`VIOLATION_SEVERITY_CRITICAL` — were dead. Following them found the
rest.

## Why they were dead

They are the vocabulary of the rule engine archived in
`legacy-rule-engine/`: rule code prefixes, rule categories, rule
severities, validator class names, rule directory paths, violation
categories, CLI option names for commands that no longer take them.
The engine went; its vocabulary stayed.

`linter/constants/rules.py` was imported by **exactly one module** — its
own package's `__init__.py`, which re-exported the names, and nothing
imported them from there either. All 54 were reachable only through a
re-export nobody used.

None of the 344 appears in `sdk-manifest.json`: the manifest indexes
classes and functions, not module-level constants, so removing them
dropped **nothing** from the published API index.

## Two things the method got right

**Check internal uses, not just external ones.** A first pass that only
looked outward would have kept several names nothing uses at all, and
removed at least one (`_NOT_ANALYSABLE`) that its own file uses.

**Iterate.** Removing 219 from `miri_py/constants/` made 14 more dead —
constants whose only readers were other dead constants. The sweep ran
until a round removed nothing.

## Duplication worth knowing about

`DEFAULT_TIMEOUT_SECONDS` was declared three times:

| where | value | status |
|---|---|---|
| `constants/config.py` | `30` | live — the app default |
| `linter/checks/subprocess_runner.py` | `20.0` | live — the per-tool wall clock |
| `linter/constants/rules.py` | `30` | dead, removed |

The two live ones are genuinely different timeouts that happen to share
a name. Worth knowing before someone "deduplicates" them.
