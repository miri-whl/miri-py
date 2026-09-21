# Read the Report

`miri score` prints a lot. This is what each part is for, in the order it is
useful — and which parts to ignore until you need them.

## Start at the bottom: the work order

Scroll past the score. The Substance section opens with the only part that tells
you what to do next:

```text
Work order — cheapest first
  1. usage-patterns.json — 1 document to regenerate
  2. api-graph.json — 1 document to generate
  3. MIRI-CONFORMANCE.json — 1 rebuild with miri build --attest
  4. docs/ — 9 doc file(s) to edit
  5. examples/ — 44 example file(s) to write
```

Each row prices itself in the unit you actually spend — documents to generate,
files to edit, examples to write — and they are sorted cheapest first. The top
three above are a rebuild with different flags. The bottom one is weeks.

Rows that are **not owed** never appear here. A conditional document the standard
does not ask this release for stays out of the queue rather than sitting at the
top looking urgent.

## The score, and its denominator

```text
Conformance: 100% of 48.0 (UNDETERMINED — 6 MUST not assessed)
Health:      100.0/100 via weighted_linear/balanced@1 (0 violation(s))
```

**Conformance is a gate, not a grade.** One failed MUST makes a wheel
non-conforming at any percentage. The number is the earned share of the weight
that was *assessed*, which is why the denominator is printed with it — `100% of
48` and `100% of 57` are the same percentage over different amounts of evidence,
and the second one ran the examples.

**Three verdicts, not two:**

- `CONFORMING` — every MUST was assessed and passed.
- `NON-CONFORMING` — a MUST failed. Decisive at any score.
- `UNDETERMINED` — no MUST failed, but some could not be assessed. Neither known
  to conform nor known to fail. Re-run with the capability named in the skip
  banner to settle it.

**Health is a dashboard.** It grades the severity of what is wrong. It never
gates anything.

## First move

On a wheel with failures, this appears near the top:

```text
First move — 11 MUST failure(s) trace to 2 root artifact(s):
  MIRI-PY-006 — agent-metadata/ present — fixing it also clears MIRI-PY-007,
  MIRI-PY-008, MIRI-PY-018, MIRI-PY-019, MIRI-PY-020, MIRI-PY-021, …
One command creates these artifacts at build time: pip install miri-py && miri build
```

Most failures cascade. Eleven failures usually are not eleven problems — they are
two, and nine consequences. Fix the roots.

## The layout card

Two trees side by side: what the wheel ships, and where it belongs.

```text
THIS WHEEL SHIPS                        CANONICAL MIRI LAYOUT
  patitur_sdk_api_client/ 1366 files      patitur_sdk_api_client/
  .data/data/docs/ 155 files                agent-metadata/ 0 of 5 core document(s)
  → installs to <venv>/docs/ — ORPHANED     examples/*.py ← move the 59 files here
```

This one catches a failure that is invisible in a wheel listing: content shipped
in the PEP 427 `.data` scheme is spec-legal, installs to the environment root,
and lands **detached from the package** — so nothing importing your package can
find it. The card names the destination each tree actually installs to, and the
moves that would fix it.

`orphaned` and `detached` mean the files exist but no reader will reach them.
`missing` means nothing ships at all. The legend distinguishes them.

## The substance inventory

One row per teaching artifact, with five columns that answer different questions:

| Column | Answers |
|---|---|
| Score | How far to the target, 0–100 |
| Measured (tool) | The actual number, and the deterministic lens that produced it |
| Target | The number to reach, stated explicitly |
| What to do | The next action, in units of work |

Two things worth knowing about this section:

- **It is report data, never a score input.** Substance cannot raise or lower
  conformance. It exists because a wheel can pass every structural check and
  still teach an agent nothing.
- **`READ, NOT RUN this run`** on the examples row means the complexity and
  error-handling numbers came from parsing, not running. Pass `--execute` to
  make them evidence rather than inference.

## The check tables

The full checklist, grouped by category, with a `pass`/`fail`/`skipped` per
check. Read these when you want to know *why* something failed — each failure
links to a fix card further down with the violation, the reason, and a suggested
correction.

Two details that confuse people:

- **A skipped check is credited neither way.** It leaves the denominator
  entirely. "Not applicable" means the trigger was absent; "not assessed" means a
  capability was missing, and the flag that would settle it is named.
- **A `pass` on an absent optional file** carries a note saying so — `pass with
  the file absent` — because those checks fire only on a shipped file that is
  wrong, and a bare "pass" reads as "present and valid".

## Formats

```bash
miri score pkg.whl                          # this, in the terminal
miri score pkg.whl --format pdf -o r.pdf    # the same, paginated, for sharing
miri score pkg.whl --format json -o r.json  # lint-report-v1, for a pipeline
```

The JSON carries everything the console and PDF render, including the work order
and the layout data — the renderers compute nothing the report does not already
hold.
