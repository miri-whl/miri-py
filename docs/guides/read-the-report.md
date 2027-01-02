# Read the Report

`miri score` prints its parts in this order:

1. the summary panel: conformance, health, the failed MUSTs and the forfeited count
2. the First move block, only when a MUST check failed
3. the "Since" block, only when you pass `--compare-to`
4. Section Scores, one bar per checklist category
5. the check table
6. the work order
7. the layout card
8. Substance Scores (five lens bars) and the substance inventory
9. a "How measured" note and a footer naming the standard version, the checklist
   version and commit, the miri-py version and the run time

Read First move when there is one, because it names the few fixes that clear the most
failures. Then read the work order. The score, the layout card and the inventory come
next, and the check tables can wait until you need to know why a check failed.
The PDF report (`--format pdf`) carries the same data and adds the grade
scale, a Miri Core line and a fix card for each failure. The console prints none of
those three.

## Start with the work order

The work order prints after the check table, just before the layout card. It is
the part that tells you what to do next. This one comes from a small test package
whose docs ship in the wrong place:

```text
Work order — blockers first, then cheapest
  1. unblocks the rest — layout vs PEP 427 / canonical — 1 file(s) to move
  2. usage-patterns.json — 1 document to regenerate
  3. api-graph.json — 1 document to generate
  4. MIRI-CONFORMANCE.json — 1 rebuild with miri build --attest
```

Each row prices itself in the unit you spend: documents to regenerate, files to
move, examples to write. Rows are sorted cheapest first. A row that gates the
others goes to the top, marked "unblocks the rest", and the heading changes from
"cheapest first" to "blockers first, then cheapest". Here the docs install outside
the package, and any content generated before the move would land where no reader
can find it.

The `api-graph.json` row is optional. The standard has withdrawn its check,
MIRI-PY-010, and skipping the row costs nothing.

Rows that are **not owed** never appear. A conditional document that the standard
does not ask of this release stays out of the queue instead of sitting at the top
looking urgent.

## The score and its denominator

```text
Conformance: 90% of 48.0 (UNDETERMINED — 6 MUST not assessed)
Health:      98.8/100 via weighted_linear/balanced@1 (3 violation(s))
```

**Conformance is a gate.** One failed MUST makes a wheel non-conforming at any
percentage, and the standard caps the printed score of such a wheel at 74. The
number is the earned share of the weight that was assessed. The denominator is
printed beside it because it changes with the run. The package above scored
`90% of 48.0` offline and `91% of 58.0` with `--execute --yes`. The second run
also assessed the examples, the discovery functions and graceful degradation.

The verdict takes one of three values:

- `CONFORMING`: every MUST was assessed and passed, and the score is at least 50.
- `NON-CONFORMING`: a MUST failed, or the score is below 50. A failed MUST decides
  the verdict at any score.
- `UNDETERMINED`: no MUST failed, but at least one could not be assessed. The
  wheel is neither known to conform nor known to fail. Re-run with the flag that
  the check's Detail column names to settle it. The six unassessed MUSTs above need
  `--execute` (three) and a previous release (three).

**Health is a dashboard.** It grades the severity of what is wrong and never
gates anything.

## Grade bands

The standard grades a conforming wheel by its conformance score:

| Band | Score | The standard's label |
|---|---|---|
| Gold | 90 to 100 | agent-native |
| Silver | 75 to 89 | agent-ready |
| Bronze | 50 to 74 | partially legible |
| below Bronze | under 50 | non-conforming |

Gold carries one more condition. A wheel published on a public index reaches Gold
only if MIRI-PY-005 passes. That check verifies the wheel's PEP 740 attestations,
and a wheel that scores 90 or more without them is capped at Silver. MIRI-PY-005
runs only with `--network`, and a run without it can't grade a public wheel Gold.
When this condition holds a wheel at Silver, the console and the PDF name the check,
and the JSON lists it in `scores.conformance_detail.gold_withheld_by`. A wheel that
declares itself private is exempt.

A band applies only to a conforming wheel. A failed MUST makes the wheel
non-conforming whatever the score, and an unassessed MUST leaves it undetermined.
The console prints the verdict, and the band only when a wheel misses Gold this way. The JSON carries it as
`scores.grade`, and the PDF draws the bands on a scale under the score.

The standard also names a smaller profile, **Miri Core**: 14 checks covering the
packaging baseline (MIRI-PY-001 to 005), JSON hygiene (013), the `lifecycle.json`
identity and advisory fields (018 to 023), support-status coherence (033) and
graceful degradation (040). A package is Core-conforming when it passes every MUST
in that set, and the standard recommends Core as the first goal. The PDF prints a
Miri Core line under the score and marks each Core check with a dot in the
check tables. For google-ai-generativelanguage 0.6.15 the line reads "7 Core check(s)
still failing".

The bands, the provenance condition and both profiles are defined in the
standard's checklist, under
[Scoring Model](https://github.com/miri-whl/miri-standard/blob/main/standards/python/linter-checklist.md#scoring-model)
and
[Conformance Profiles](https://github.com/miri-whl/miri-standard/blob/main/standards/python/linter-checklist.md#conformance-profiles).

## First move

When MUST checks fail, the report puts a First move block right after the summary.
It groups the failures by the check that causes them, and says how to fix each one.
For six 1.17.0 the console prints this, shortened here to the first step of each fix:

```text
First move — 11 MUST failure(s), 2 root cause(s)
  1. MIRI-PY-006 — agent-metadata/ present
     Add the agent-metadata/ directory and generate its files at build time.
     clears 9: 007, 008, 018, 019, 020, 021, 022, 023, 033
     • Run the Miri generation step at build time so `src/<package>/agent-
       metadata/` is populated before the backend collects files
     …
  2. MIRI-PY-014 — Quickstart exists
     Add a minimal runnable quickstart example.
     • Add examples/quickstart.py demonstrating the minimal install-to-first-
       result flow: import, configure, one call, printed result
     …
  Then run: miri build
```

Most failures cascade. On this wheel, eleven failures come from two missing
artifacts, and fixing those two re-evaluates the other nine. In the PDF, a line
under the block counts the unassessed checks by the flag that would assess them: "3 with
--network · 3 with --execute · 4 with --previous-release".

## The layout card

The layout card is a table with two columns. "This wheel ships" lists what the
wheel contains and where pip installs it. "Canonical MIRI layout" lists where each
part belongs. On the same test package:

```text
                        Layout — this wheel vs canonical
┏━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━┳━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━┓
┃ This wheel ships                      ┃ Canonical MIRI layout                ┃
┡━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━╇━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━┩
│ tinysdk/ [2 file(s)]                  │ tinysdk/                             │
│ importable code — installs attached   │ the import package — everything      │
│                                       │ below survives install               │
│   agent-metadata/ [4 file(s)]         │   agent-metadata/ [3 of 4 core       │
│ 3 core + 1 other (api-graph, README)  │ document(s)]                         │
│                                       │ undetermined this run:               │
│                                       │ changelog.json; not owed by this     │
│                                       │ release: migration-guide.json        │
│   examples/ [1 file(s)]               │   examples/*.py [1 file(s)]          │
│                                       │ runnable — MIRI-PY-015 executes them │
│                                       │ under --execute                      │
│ tinysdk-1.0.0.dist-info/              │   docs/*.md                          │
│ AGENT_EXAMPLES.json ✓                 │ ← move the 1 misplaced file(s) here  │
│ .data/data/docs/ [1 file(s)]          │   dist-info/AGENT_EXAMPLES.json      │
│ → installs to <venv>/docs/ — ORPHANED │ generated by miri build once         │
│                                       │ examples are in-package              │
└───────────────────────────────────────┴──────────────────────────────────────┘
```

The card catches a failure that a wheel listing hides. Content shipped in the
PEP 427 `.data` scheme is legal, installs to the environment root and lands
**outside the package**. Nothing that imports the package can find it there. The
card names the place each tree installs to and the move that would fix it.

The console colours each entry by its status. The PDF prints a legend under the
card: `attached` installs with the package, `orphaned` is PEP 427 `.data` that
lands at the venv root, `detached` is a stray root, `incoming` is a slot that a
listed move fills, and `missing` means nothing ships. A file marked `orphaned` or
`detached` exists, and no reader will reach it. A `missing` one was never shipped.

## The substance inventory

Substance Scores draws five bars: examples exercise the surface, docs mention the
surface, manifest purposes filled, source docstrings, and usage patterns (against a
target of 3). The inventory below it has one row per teaching artifact, 15 rows on
the current report, and five columns:

| Column | Answers |
|---|---|
| Artifact | The document or directory the row covers |
| Score | How far it is to the target, 0 to 100, or `n/a` for an optional artifact that does not ship |
| Measured (tool) | The measured number, and the deterministic lens that produced it |
| Target | The number to reach, stated explicitly |
| What to do | The next action, in units of work |

Two points about this section:

- **It is report data and never a score input.** Substance cannot raise or
  lower conformance. It exists because a wheel can pass every structural check
  and still teach an agent nothing.
- **`READ, NOT RUN this run`** on the examples row means the complexity and
  error-handling numbers came from parsing the examples. Pass `--execute` to run
  them and turn those numbers into evidence.

## The check tables

The console prints one table with every active check, grouped by category, in six
columns: Check, Name, Lvl (M or S), Wt, Result (`✓ pass`, `✗ fail` or `– skip`)
and Detail. Read it when you want to know why something failed. On the console the
Detail column carries the violation, and for a pass that rests on part of its
population, what it measured (`1 of 2 example(s) executed, 1 exempt` on
MIRI-PY-015). The PDF adds a fix card for each failure
under "Violations & Suggested Fixes". Each card gives the level and severity, why
the check matters, the violation, a suggested fix and the target state, and a
failure caused by another one collapses under its root. The PDF also links each
check id to its page on the standard.

Two details confuse people:

- **A skipped check is credited neither way.** It leaves the denominator.
  `not applicable` means the trigger was absent, and it is the only reason that
  does not withhold the verdict. Every other reason reads `not assessed`, and the
  Detail column says what would change the answer. Usually that is a flag
  (`not assessed — re-run with --network`). Two reasons name no flag.
  `comparison_not_possible` says the inputs arrived and cannot settle the
  question, which is what you get when the previous release you passed carries no
  metadata to compare against; no re-run reaches it. `not_implemented` says the
  gap is in the linter rather than in your wheel, and it carries a blocker saying
  which gap. Some blockers name a way out that is not a flag: an execution check
  forfeits when your `Requires-Dist` packages are absent, because `--execute`
  runs your examples in a child of miri's own interpreter, and running miri from
  an environment that also holds your wheel assesses the check.
- **Some checks pass when their file is absent**, because they fire only on a
  shipped file that is wrong. The PDF marks those passes in the Detail column, for
  example "pass with the file absent - structure is validated only when it ships"
  on MIRI-PY-039. The console prints a bare `pass` for them. That pass does not
  mean the file is present.

## Formats

```bash
miri score pkg.whl                          # this, in the terminal
miri score pkg.whl --format pdf -o r.pdf    # paginated, for sharing
miri score pkg.whl --format json -o r.json  # lint-report-v1, for a pipeline
```

The JSON carries the scores, the band, every check outcome, the substance rows
with their work-order effort, and the layout data. `first_move` holds the First move
block: each root cause, the checks it clears and the steps of its fix.
