---
name: prose-check
description: "Check the English in docs/, the guides, README files, blog posts and other prose with arghos: AI-voice tells, clarity, flow and cadence (free, offline), plus the paid brief check and editorial panel review. Use before merging or publishing any prose change, and when asked to check, proofread, tighten or review writing, or when a page reads as machine-written."
---

# Prose check with arghos

Readers stop trusting a page the moment it reads as machine-written, however good the content is. arghos measures
the things that give that away, so the writer never has to grade their own work. Load this skill before you edit
prose in this repo, and run the free pass before you call any doc change done. The rules the checks enforce are in
`writing-rules.md` next to this file; read them once per session.

## What arghos gives you

| Command | Cost | What it answers |
|---|---|---|
| `arghos lint` | free, offline | Mechanical AI-voice tells: em dashes, the banned word list, constructions such as "X, not Y" and self-narration |
| `arghos lint --clarity-only` | free, offline | Sentence clarity on a dependency parse: figures of speech, clausal subjects, packed sentences, flow and cadence |
| `arghos check --require sentences,flow` | free, offline | The two free gates per document, worst first, with a pass or fail |
| `arghos check --brief-map … --panel` | about 11 model calls a document | Does a cold reader get the point, the takeaways and the facts the brief fixes? |
| `arghos -C .panel/<panel> review` | about $0.60 a run | Editorial lenses read the piece and report located defects, which a chair sorts into must-fix and should-fix |

Every finding is a hypothesis about where a defect is. Check each one against the text before you act on it.

## Setup

```bash
arghos --version                      # 0.7.3 or later
~/.local/pipx/venvs/arghos/bin/python -c "import spacy"   # the clarity rules need this
pipx install --force 'arghos[clarity]'                     # only if the line above fails
```

The paid commands need `ANTHROPIC_API_KEY` in the panel's `.env`. Never print, copy or commit a `.env`.

## 1. The free pass (every prose change)

Run both on each file you changed. Markdown and HTML both work, and hard-wrapped Markdown measures the same as
unwrapped, so check the source as it is.

```bash
arghos lint --ban-em-dash --each --allow harness docs/guides/check-before-you-push.md
arghos lint --clarity-only --json docs/guides/check-before-you-push.md > .tmp/clarity.json
```

`--allow harness` exists because this repo has a real test harness; add `--allow` for any other banned word you
use as a technical term, and say why in the PR. `--ban-em-dash` makes every em dash a finding, which is the house
rule (`writing-rules.md`, section 1).

For several files at once, `arghos check` gives one pass or fail per document:

```bash
arghos check --require sentences,flow docs/*.md docs/guides/*.md docs/development/*.md
```

## 2. Reading the result

`arghos lint` prints `file:line severity kind: quote`. Fix every one, or allow the word on purpose.

The clarity JSON holds the numbers. Read these keys:

| Key | Ceiling | What it means |
|---|---|---|
| findings with `"tier": "fail"` | 0 | A sentence a reader will misread: a figure of speech, a clausal subject, an intensifier |
| `clarity.jumps_per_100` | 25 | How often a sentence starts from nothing the sentence before set up |
| `clarity.cadence.comma_tail_rate` | 5 | Sentences that trail into an extra comma clause ("…, so …", "…, which …") |
| `clarity.cadence.paragraph_closers` | 1 | Paragraphs that end on a summing-up line ("So …", "That is …") |
| `clarity.cadence.echo_openers` | 0 | A sentence that opens by repeating the last one's words |
| `clarity.cadence.clause_chain_rate` | 1 | Sentences built from three or more chained clauses |

Reread the sentences in the `read` tier and fix the ones that are unclear. The `info` tier is counted and hidden unless you pass `--verbose`.
Each cadence block also lists the offending sentences (`comma_tail_sentences` and so on), so you can go straight
to them.

Flow means nothing on a short or reference page. Look at `clarity.pairs` first: under about 15 pairs, ignore
`jumps_per_100`. A command reference, a table-heavy page or a page of short sections will always score high, and
that is fine. Flow matters on guides, explanations and blog posts.

## 3. Fixing

Work top down, because sentence fixes made one at a time make flow worse:

1. **Structure.** Every section does one job for the reader. Cut or merge a section that does none.
2. **Paragraphs.** Each paragraph moves the section forward. Open each sentence from something the one before set
   up: a shared noun, "it" or "this", or a connecting word.
3. **Sentences.** Clear the fail tier, then reread the `read` tier.

Then run the free pass again. If the sentence checks pass and flow got worse, rewrite the paragraph as a whole
instead of patching more sentences.

Rules that keep the fixes honest:

- Don't game the measure. Adding "This" to the front of every sentence lowers `jumps_per_100` and makes the prose
  worse. A high number points to a paragraph that needs rewriting.
- Never change a number, a version, a command or a check ID to make a sentence read better. Check counts come from
  `miri_py.features.score.get_registry().active()`, never from memory; they move every release.
- If you reword a step, rerun the command it describes.
- In text that quotes the standard (MUST, SHOULD, check rationales), keep the exact wording even when the clarity
  rules flag it.

## 4. Paid checks

Run these only when the free pass is clean and the piece is long or public (a blog post, the README, a new guide).
Ask before spending: the commands print an estimate and wait for confirmation unless you pass `--yes`.

### Against a brief

A brief says who the reader is, the one point, the takeaways and the facts that must survive (see the
`rewrite-to-brief` skill). `arghos check` then measures whether a cold reader gets them:

```bash
arghos check --brief-map memory-bank/briefs/brief-map.yaml --panel --reads 3 \
  --save memory-bank/briefs/scorecards --label round-2 docs/guides/gate-your-release.md
arghos check --compare memory-bank/briefs/scorecards docs/guides/gate-your-release.md   # free: reads saved scorecards
```

Read the evidence in the saved scorecard (`review.reads[].one_point`, `skim_from`, `takeaways[].reason`), not just
the pass or fail.

### Editorial panel

Local panels live in `.panel/` (gitignored): `blog-review` for long technical posts, `report-review` and
`tinystat-review` for their own pieces. Each holds its lenses in `.panel/<panel>/.panel/lenses.yaml` and reads the
plain-text corpus in `.panel/<panel>/.panel/scenarios/<scenario>/artifacts/`. Put a `.txt` export of the piece
there, update the scenario's `corpus_facts` (what the piece argues, what is already verified, what was rejected
last round and why), then:

```bash
arghos -C .panel/blog-review review --scenario blog --label <piece>-rev-N --max-cost 2
```

The run lands in `.panel/blog-review/runs/<timestamp>/` with `review.html` and `review.json`. Recording rejected
findings in `corpus_facts` stops the next run from raising them again.

## Before you call it done

- `arghos lint --ban-em-dash` reports 0 findings on every changed file (allowed terms aside).
- The clarity fail tier is 0, and the cadence numbers sit under the ceilings above.
- Flow is under 25 jumps per 100 on any guide or post with 15 or more pairs.
- Every command, number and check ID in the text was checked against the code.
