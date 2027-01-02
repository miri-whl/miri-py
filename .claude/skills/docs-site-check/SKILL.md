---
name: docs-site-check
description: "Audit the miri-py docs site (docs/, published at miri-whl.github.io/miri-py) for structure, accuracy, clarity and machine-sounding prose before changing it, then fix it page by page. Use when asked to review, audit, restructure or rewrite the docs site or its pages, or to check the site before a docs deploy."
---

# Docs site check

A docs page has a job: the reader arrives with a task and leaves able to do it. The rule for site work is **audit
everything first, agree the fixes, then edit**. The checks below use arghos the same way the `prose-check` skill
does; load that skill for what each number means.

## 1. Build the site and run the free checks

The sources are `docs/**/*.md` and the nav is `mkdocs.yml`. Measure the Markdown sources, because the built HTML
adds navigation text to every page. Build the site anyway, because a page that fails to build or drops out of the
nav is the first defect to find.

```bash
poetry run mkdocs build --strict --site-dir .tmp/docs-site     # --strict fails on broken links and nav entries
arghos check --require sentences,flow --json $(find docs -name '*.md') > .tmp/docs-check.json
arghos lint --ban-em-dash --allow harness docs
```

Flow is meaningless under about 15 sentence pairs. Ignore it on the short and reference pages, and weigh it on the
guides (`docs/guides/`), which are meant to be read top to bottom.

## 2. Read the pages (no edits yet)

For a full audit, split the site into areas and read each one (parallel subagents work well):

1. **Structure and navigation:** `mkdocs.yml` nav against the files on disk; pages that no nav entry reaches; the path from
   `index.md` to installing, to the first `miri score`, to gating a release.
2. **The guides** (`docs/guides/`): does each guide do the job its title promises, and does every command in it
   run as shown against the current CLI (`miri --help`, `miri <command> --help`)?
3. **Contributor pages** (`docs/development/`, `docs/project/`): do they match the code as it is now? The rules
   engine and `miri lint` are gone since 0.7.0; any page that still describes them is stale.
4. **Facts across pages:** check counts, version numbers, schema names and file locations agree with each other
   and with the code. Counts come from `miri_py.features.score.get_registry().active()`.

Each area writes a findings table to `.tmp/docs-audit/<area>.md`: id, page, location, what is wrong, category
(structure, accuracy, clarity, voice, mechanics), severity, and a one-line fix direction. "High" means a reader
following the page gets a wrong result or a command that fails. Merge the areas into `.tmp/docs-audit/AUDIT.md`
with a prioritized fix list, and **stop for the maintainer's approval** before editing.

## 3. Fix page by page

Fix site-level problems first (navigation, a fact repeated wrongly across pages), because one fix changes several
pages. Then go page by page, in the order a new user meets them: `index.md`, `install.md`, the guides, then the rest.

On each page, work structure, then paragraphs, then sentences, as in the `prose-check` skill. Rerun every command
the page shows after you change it, and paste real output rather than writing it from memory.

## 4. Gates for a page

| Gate | Pass |
|---|---|
| builds | `mkdocs build --strict` is clean and the page is in the nav |
| runs | every command on the page runs as shown against the current CLI |
| facts | counts, versions, names and paths match the code |
| sentences | clarity fail tier 0 |
| voice | `arghos lint --ban-em-dash` reports 0 findings |
| flow | at most 25 jumps per 100 pairs, on pages with about 15 or more pairs |
| maintainer | read by the maintainer, or by a paid panel for a long guide (see `prose-check`, section 4) |

## 5. Ship

Rebuild with `--strict`, open the changed pages with `poetry run mkdocs serve`, and give the maintainer the commit
command (the `/commit-cmd` command). The website publishes itself when the change reaches `main`.
