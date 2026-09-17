# archive/

Code that no longer runs, kept for reference rather than deleted.

Nothing here is imported by `src/miri_py/`, collected by pytest, checked
by ruff or mypy, or counted by any metric script. It is excluded in
`pyproject.toml` and in the CI workflow. Treat it as a git-tracked
record, not as source.

## legacy-wheel-discovery

The legacy twin of `linter/wheel_discovery.py`: four modules (engine,
models, strategies), 234 statements at 0% coverage with zero importers
anywhere — the only references were the duplicate-class-names allowlist
that existed because its `WheelDiscoveryEngine` shadowed the live one.
Archived 2026-09-17. See
[legacy-wheel-discovery/README.md](legacy-wheel-discovery/README.md).

## dead-linter-config

`miri_py.linter.config` — a configuration model that configured nothing.
Nothing under `src/` read it, so setting `strict_mode` changed no
observable behaviour, and all four of its names were in this project's
own published sdk-manifest. See `dead-linter-config/README.md`.

## legacy-rule-engine

The declarative rule engine that predated `linter/checks/`, removed on
2026-09-10.

It defined 16 rules — `FILE-001`..`008`, `WHL-001`..`004`,
`MIRI-001`..`004` — none of which are MIRI Standard checks. The standard
is the 40 committee-owned `MIRI-PY-001`..`040` definitions vendored under
`linter/checks/data/`, and it covers none of these codes.

Why it went:

- **13 of the 16 never executed.** `ProfileLoader.load_built_in_profiles`
  indexed each profile under its display name ("Wheel Standard
  Compliance") while its one caller looked it up by slug
  ("wheel-standard-compliance"), so every lookup raised `ValueError`,
  was swallowed, and fell back to three hardcoded file rules. All five
  profiles were unreachable, and with them every `WHL-*` and `MIRI-*`
  rule.
- **The three that did execute were wrong.** On this project's own
  wheel — which `miri score` rates 79/100 SILVER, CONFORMING — they
  reported "missing README" and "missing LICENSE" as errors. The licence
  is at `dist-info/licenses/LICENSE` (PEP 639) with `License-File:
  LICENSE` in METADATA; the README is the 15,515-character METADATA
  `Description` with `Description-Content-Type: text/markdown`. The
  rules declare `applies_to: ["wheel", "source", "installed"]` — they
  were written for a source tree and pointed at a wheel.
- **Every finding was recorded twice**, because `validators/standard_whl.py`
  and `linting/rule_execution.py` both executed the same rules into the
  same result.
- **Ten of the sixteen duplicated a standard check, and worse.**
  `WHL-001` "Valid Wheel ZIP Structure" against `MIRI-PY-001`, which
  verifies RECORD against the archive both ways, recomputes every
  sha256, and rejects md5/sha1. `MIRI-001` "MIRI Manifest Present"
  against `MIRI-PY-007`, which schema-validates the manifest and
  resolves its `api_index` against the installed surface.

The six checks with no standard equivalent — README, LICENSE, CHANGELOG,
MANIFEST.in, a tests directory, wheel size — are general packaging
hygiene. MIRI is an agent-readiness standard and does not cover them.
Wanting them back is a proposal to the committee, not a revival of this.

`miri validate-rules` validated these definitions against their schema.
It is deprecated rather than removed, per MIRI-CLI-031/032: see
`cli/deprecations.py`.

## dead-reporting/

`linter/reporting/`, 1,476 source lines and 948 test lines. Imported by
nothing under `src/` and absent from `sys.modules` after the full CLI
and the full linter load. Its only consumer, `cli/lint.py`, was deleted
on 2026-09-08; the commit that deleted it recorded that the package was
left referenced by nothing, and that went unactioned for three days.
`EnhancedConsoleReporter` was advertised in our own sdk-manifest. See
[dead-reporting/README.md](dead-reporting/README.md).

## dead-complexity-details/

`ComplexityDetails` and `ComplexityMeasurement.as_details()`, one class
and one method. The method had no caller anywhere, and
`ComplexityMetrics` has no field for what it built — every other
`as_details` in the package lands on a named field of its parent. It was
also redundant: four of its five fields already sit on
`ComplexityMetrics`, one of them spelled `functions_count` there against
`functions_analyzed` here. See
[dead-complexity-details/README.md](dead-complexity-details/README.md).

## dead-type-aliases/

Twelve of the fourteen type aliases in `core/types.py`, referenced by
nothing in `src/` or `tests/` and absent from the sdk-manifest. Seven of
them aliased a builtin to a synonym — `FilePath = Path`, three separate
names for `list[str]` — which is how a reader loses track of which one a
function returns. See
[dead-type-aliases/README.md](dead-type-aliases/README.md).

## dead-rule-constants/

90 constants left behind when `legacy-rule-engine/` was archived: all 54
in `linter/constants/rules.py`, which was imported only by its own
package `__init__` and whose names nothing imported from there either,
plus 36 of 45 in `linter/constants/validation.py`. Rule prefixes,
categories, severities, validator class names and directory paths — the
vocabulary of an engine that is gone. See
[dead-rule-constants/README.md](dead-rule-constants/README.md).
