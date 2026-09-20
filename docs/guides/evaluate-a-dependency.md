# Evaluate a Dependency

You are considering a package, or you already depend on one, and you want to know
what an agent will find when it tries to use it. You do not control this package
and cannot change it. You just want an answer.

`miri score` works on any wheel — you do not need the source, the project, or the
publisher's cooperation.

## Score it

```bash
pip download --no-deps --only-binary :all: google-ai-generativelanguage
miri score google_ai_generativelanguage-0.6.15-py3-none-any.whl
```

```text
╭────────────── MIRI Score — google-ai-generativelanguage 0.6.15 ──────────────╮
│ Conformance: 21% of 48.0 (NON-CONFORMING — 11 MUST failed)                   │
│ Health:      41.0/100 via weighted_linear/balanced@1 (13 violation(s))       │
│ MUST failures — non-conforming regardless of score:                          │
│   • MIRI-PY-006 — agent-metadata/ present                                    │
│   • MIRI-PY-007 — sdk-manifest.json valid                                    │
│   • MIRI-PY-014 — Quickstart exists                                          │
│   • MIRI-PY-018 — lifecycle.json valid                                       │
│   …                                                                          │
│ Forfeited (skipped): 10 check(s)                                             │
╰──────────────────────────────────────────────────────────────────────────────╯
```

Read that as three separate facts, because they answer different questions:

- **21% of 48.0** — of the weight this run could assess, a fifth was earned. The
  denominator travels with the score on purpose: `21% of 48` and `21% of 57` are
  not the same claim, and the second one ran the examples.
- **NON-CONFORMING** — eleven MUST checks *failed*. This is a gate, not a grade;
  it would say the same at 89%.
- **Forfeited: 10** — ten more checks could not be assessed at all in this run.
  They are not failures and not passes. Nobody looked.

What this particular wheel is telling you is simple: **it ships no agent
metadata at all.** It is a perfectly good Python package that was never built
for an agent to read.

## Decide what you are actually asking

The score alone rarely answers the real question. Two different concerns:

**"Will an agent use this correctly?"** → look at what it teaches. The Substance
section reports how much of the declared API the examples exercise, whether the
docs carry runnable code, and whether any of it survives installation. A package
can score well on structure and still teach an agent nothing.

**"Is this package maintained?"** → look at `lifecycle.json` and the freshness
checks. Those need a previous release to compare against:

```bash
miri score current.whl --previous-release previous.whl
```

Without it, the checks that detect a release which changed the API and never said
so are reported as forfeited — they do not pass.

## Get more evidence

Two capabilities are off by default, and both change what the score means:

```bash
# Verify published attestations, advisory sources, registry claims
miri score pkg.whl --network

# Actually run the examples instead of only parsing them
miri score pkg.whl --execute --yes
```

**`--execute` runs code from the wheel with your privileges.** For a package you
already trust and install, that is no worse than importing it. For a wheel you
are evaluating precisely *because* you do not trust it, use a disposable
environment. The tool refuses to execute without explicit consent for this
reason.

## Share the finding

```bash
miri score pkg.whl --format pdf -o assessment.pdf     # for a human
miri score pkg.whl --format json -o assessment.json   # for a pipeline
```

The JSON is `lint-report-v1`, and every report pins the checklist version and the
exact commit of the check definitions it was scored against — so a report from
six months ago cannot be silently mistaken for a current one.

## Track it over time

If you re-evaluate a dependency at each upgrade, keep the previous report and ask
what moved:

```bash
miri score new.whl --compare-to last-assessment.json
```

```text
Since 2026-09-20T07:06:14+00:00 (offline defaults, nothing executed)
  ▲ examples/: 11 → 57
  ▼ docs/: 100 → 40
  newly owed: changelog.json
```

If the two runs had different capabilities, the comparison says so rather than
presenting a delta that reads as progress.

## What a good result does not prove

A conforming wheel means the metadata is present, internally consistent and
current. It does not mean the library is well designed, the examples are
idiomatic, or the maintainer will answer your issue. Those remain your judgment.
