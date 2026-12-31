# Evaluate a Dependency

You are considering a package, or you already depend on one, and you want to know
what an agent will find when it tries to use it. You do not control this package
and cannot change it. You just want an answer.

`miri score` works on any wheel. You do not need the source, the project or the
publisher's cooperation.

## Score it

```bash
pip download --no-deps --only-binary :all: google-ai-generativelanguage==0.6.15
miri score google_ai_generativelanguage-0.6.15-py3-none-any.whl
```

```text
╭────────────── MIRI Score — google-ai-generativelanguage 0.6.15 ──────────────╮
│ Conformance: 19% of 48.0 (NON-CONFORMING — 11 MUST failed)                   │
│ Health:      40.8/100 via weighted_linear/balanced@1 (14 violation(s))       │
│ MUST failures — non-conforming regardless of score:                          │
│   • MIRI-PY-006 — agent-metadata/ present                                    │
│   • MIRI-PY-007 — sdk-manifest.json valid                                    │
│   • MIRI-PY-008 — usage-patterns.json valid                                  │
│   • MIRI-PY-014 — Quickstart exists                                          │
│   • MIRI-PY-018 — lifecycle.json valid                                       │
│   • MIRI-PY-019 — purl coherence                                             │
│   • MIRI-PY-020 — Distribution & registry declared                           │
│   • MIRI-PY-021 — Advisory sources present                                   │
│   • MIRI-PY-022 — Private-source rule                                        │
│   • MIRI-PY-023 — Update check declared                                      │
│   • MIRI-PY-033 — Support status coherent                                    │
│ Forfeited (skipped): 10 check(s)                                             │
╰──────────────────────────────────────────────────────────────────────────────╯
```

The command exits 1. The panel states three separate facts, and each answers a
different question:

- **19% of 48.0** is the share of the assessed weight that the wheel earned. This
  run could assess checks worth 48 points. The denominator moves with what the run
  is allowed to do: the same wheel scores 19% of 58.0 with `--execute --yes` and
  18% of 55.0 with `--network`. Compare two scores only when their
  denominators match.
- **NON-CONFORMING (11 MUST failed)** is the verdict. One failed MUST makes a wheel
  non-conforming at any score, and the standard caps the score of such a wheel at
  74. A small test package that earned 90% of its assessed weight, with one failed
  MUST (no `changelog.json` after a previous release), printed
  `74% of 61.0 (NON-CONFORMING — 1 MUST failed)`.
- **Forfeited: 10** counts the checks this run could not assess. Three need
  `--network`, three need `--execute` and four need a previous release. A forfeited
  check counts as neither a pass nor a failure and leaves the denominator. While a
  forfeited check is a MUST, the wheel cannot be called conforming.

This wheel ships no agent metadata at all. Most of the MUST failures follow from
the missing `agent-metadata/` directory, and the rest from the missing
quickstart example. It is a working Python package that was never built for an agent to read.

## Decide what you are asking

The score alone rarely answers the question you came with. Two concerns need
different parts of the report.

**Will an agent use this correctly?** Look at what the wheel teaches. The Substance
section reports how much of the declared API the examples exercise and the docs
mention, whether the docs carry runnable code, and whether any of
it survives installation. For this wheel the examples exercise 0 of 494 symbols, the docs
mention 0 of 494, and 2694 of 3445 public definitions carry a docstring. A package
can pass the structural checks and still teach an agent nothing.

**Is this package maintained?** Look at `lifecycle.json` and the checks that
compare releases. Those need the previous wheel:

```bash
pip download --no-deps --only-binary :all: google-ai-generativelanguage==0.6.14
miri score google_ai_generativelanguage-0.6.15-py3-none-any.whl \
  --previous-release google_ai_generativelanguage-0.6.14-py3-none-any.whl
```

With 0.6.14 supplied, the score becomes `18% of 51.0` with 12 MUST failed.
MIRI-PY-041 is now assessed and fails: "a previous release exists and
agent-metadata/ ships no changelog.json". MIRI-PY-030, 034 and 043 stay unassessed
on this wheel, because they compare the API that each release declares in
`sdk-manifest.json` and neither release ships one. Their Detail column says that
the supplied wheels could not be compared. When a release removes an interface,
MIRI-PY-034 also needs a second previous release.
Without a previous release, these checks are reported as forfeited and never
as passed.

## Get more evidence

Two capabilities are off by default, and both change what the score means:

```bash
# Check attestations, VEX and security-policy URLs against live endpoints
miri score pkg.whl --network

# Run the examples and the discovery functions instead of only parsing them
miri score pkg.whl --execute --yes
```

Measured on google-ai-generativelanguage 0.6.15, with 0.6.14 as the previous
release in the last row. The first two rows were re-checked against MIRI Standard
0.8.0 and did not move:

| Run | Conformance | MUST failed | Forfeited |
|---|---|---|---|
| offline (the default) | 19% of 48.0 | 11 | 10 |
| `--network` | 18% of 55.0 | 12 | 7 |
| `--execute --yes` | 19% of 58.0 | 13 | 7 |
| `--network --execute --yes` | 18% of 65.0 | 14 | 4 |
| all three capabilities | 18% of 68.0 | 15 | 3 |

With `--network`, MIRI-PY-005 finds no PEP 740 attestations on the index, MIRI-PY-027
finds no declared security policy, and MIRI-PY-009 counts 32 earlier published
versions with no migration guide. With `--execute`, MIRI-PY-015 finds no examples to
run and MIRI-PY-036 finds none of the discovery functions. MIRI-PY-040 passes.

**`--execute` runs code from the wheel with your privileges.** miri-py runs it in a
child process with a timeout and a network block that is best-effort only. That
child process is not a sandbox. For a package you already install and import, the
added risk is small. For a wheel you are evaluating because you do not trust it,
run the score inside a disposable container. On a terminal, `--execute` asks
for confirmation. In a script it refuses and exits 2 unless you pass `--yes` or set
`MIRI_EXECUTE=1`.

## Share the finding

```bash
miri score pkg.whl --format pdf -o assessment.pdf     # for a human
miri score pkg.whl --format json -o assessment.json   # for a pipeline
```

The exit code is the same in every format: 1 when a MUST fails. The JSON is
`lint-report-v1`. Every report records the standard version, the checklist version
and the commit of the check definitions it was scored against. The runs on this
page record MIRI Standard 0.7.4, checklist 0.3-draft and commit `9b1a707004fa`. A
reader can tell a six-month-old report from a current one by those three values.

## Track it over time

If you re-evaluate a dependency at each upgrade, keep the previous JSON report and
ask what moved:

```bash
miri score new.whl --compare-to last-assessment.json
```

On a small test package, between a 1.0.0 with no docs and a 1.1.0 that added one
docs page:

```text
Since 2026-10-31T19:38:43+00:00 (offline defaults, nothing executed)
  conformance 90% of 48.0 → 94% of 48.0
  ▲ docs/: 0 → 65
  no longer owed: docs/
```

When the two runs had different capabilities, the comparison prints a warning
before any delta. Comparing an offline report of google-ai-generativelanguage
0.6.15 with an `--execute --yes` run of the same wheel prints:

```text
  not directly comparable — the runs had different capabilities, so the numbers
measure different things
```

## What a good result does not prove

A conforming wheel means the metadata is present, internally consistent
and current. It does not mean the library is well designed, the examples are
idiomatic, or the maintainer will answer your issue. Those remain your judgment.
