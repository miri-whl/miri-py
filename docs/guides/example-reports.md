# Example reports

Real output, from real wheels, so you know what to expect before you run it.
Every block on this page was captured from the command above it against the
pinned corpus in `tests/fixtures/real_wheels/MANIFEST.json`. Nothing here is
hand-written. [Read the report](read-the-report.md) explains the anatomy; this
page is what it looks like filled in.

## A package that has never heard of the standard

```bash
miri score six-1.17.0-py2.py3-none-any.whl
```

```text
╭───────────────────────── MIRI Score — six 1.17.0 ──────────────────────────╮
│ Conformance: 19% of 48.0 (NON-CONFORMING — 11 MUST failed)                 │
│ Health:      40.8/100 via weighted_linear/balanced@1 (14 violation(s))     │
│ MUST failures — non-conforming regardless of score:                        │
│   • MIRI-PY-006 — agent-metadata/ present                                  │
│   • MIRI-PY-007 — sdk-manifest.json valid                                  │
│   • MIRI-PY-008 — usage-patterns.json valid                                │
│   • MIRI-PY-014 — Quickstart exists                                        │
│   • MIRI-PY-018 — lifecycle.json valid                                     │
│   • MIRI-PY-019 — purl coherence                                           │
│   • MIRI-PY-020 — Distribution & registry declared                         │
│   • MIRI-PY-021 — Advisory sources present                                 │
│   • MIRI-PY-022 — Private-source rule                                      │
│   • MIRI-PY-023 — Update check declared                                    │
│   • MIRI-PY-033 — Support status coherent                                  │
│ Forfeited (skipped): 10 check(s)                                           │
╰────────────────────────────────────────────────────────────────────────────╯
```

Eleven MUST failures looks like eleven problems. It is one: there is no
`agent-metadata/` directory, so the three documents are absent, the seven
lifecycle and support checks have nothing to read, and the quickstart check
finds no examples. `miri generate` addresses all eleven.

The 19% is a percentage of 48.0, not of 100. The denominator is the weight this
run could assess, and ten checks were forfeited for want of `--network`,
`--execute` or a previous release, so they are in neither the numerator nor the
denominator rather than counting against the wheel.

## The same report on eight wheels of wildly different size

| Package | Size | Conformance | MUST failed | Health |
|---|---|---|---|---|
| six | 11 KB | 19% of 48.0 | 11 | 40.8 |
| attrs | 68 KB | 19% of 48.0 | 11 | 40.8 |
| requests | 73 KB | 19% of 48.0 | 11 | 40.8 |
| click | 125 KB | 19% of 48.0 | 11 | 40.8 |
| jinja2 | 135 KB | 19% of 48.0 | 11 | 40.8 |
| google-api-core | 226 KB | 19% of 48.0 | 11 | 40.8 |
| rich | 311 KB | 19% of 48.0 | 11 | 40.8 |
| botocore | 16 MB | 19% of 48.0 | 11 | 40.8 |

Identical, down to the per-check outcome. The score measures what a package
**declares**, not how large or well written it is. `botocore` is 2023 files deep
and `six` is one module, and on the only axis the standard measures they are the
same package.

It also says what the number cannot tell you. A reader comparing two wheels by
conformance alone learns nothing about either until at least one of them has
adopted the standard.

## A package that has adopted it

```bash
make miri-score-project
```

```text
╭──────────────────────── MIRI Score — miri-py 0.8.4 ────────────────────────╮
│ Conformance: 98% of 48.0 (UNDETERMINED — 6 MUST not assessed)              │
│ Health:      99.8/100 via weighted_linear/balanced@1 (1 violation(s))      │
│ Forfeited (skipped): 10 check(s)                                           │
╰────────────────────────────────────────────────────────────────────────────╯
```

**UNDETERMINED is the expected verdict for an offline run**, not a failure. Six
MUST checks need a capability this run did not have, and the standard says a
check that could not be assessed withholds the verdict rather than passing. The
2% gap is `MIRI-PY-045`, which asks for a precomputed code index that no build
backend emits yet.

## Reading a single check

Each row names the defect in terms you can act on:

```text
│ MIRI-PY-014      │ Quickstart       │  M  │  5 │ ✗ fail │ no               │
│                  │ exists           │     │    │        │ examples/quickst │
│                  │                  │     │    │        │ art.py in the    │
│                  │                  │     │    │        │ package          │
```

`M` is the level (MUST), `5` the weight. A failure names what is wrong with the
artifact; a skip names what would assess it, usually a flag. The detail column
is deliberately specific: "in the package" matters, because a quickstart that
installs outside the import package satisfies nothing.

## Reproducing this page

```bash
make fetch-real-wheels   # pinned by URL and SHA-256, verified on download
make test-real-wheels    # the properties these reports must keep
```

The corpus is fetched rather than committed, and nothing in it is executed:
these are third-party archives, read as archives, and `--execute` is never
passed to them.
