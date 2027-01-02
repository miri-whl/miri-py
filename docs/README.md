# docs/

These files are the source for a MkDocs site. This page is for someone reading
the folder on GitHub: it says what lives where, and which page is the authority
on what.

**The site is not published yet.** `mkdocs.yml` sets `site_url` to
`https://miri-whl.github.io/miri-py/` and `make docs-deploy` would push to a
`gh-pages` branch, but that branch does not exist, GitHub Pages is not turned
on for this repository, and the URL returns 404. Read the site locally instead:

```bash
make docs-serve        # port 8000
make docs-serve-dev    # live reload, port 8001
make website           # the website in the MIRI Standard's style, port 8020
```

It is excluded from the build (`exclude_docs` in `mkdocs.yml`), because MkDocs
refuses a `README.md` beside an `index.md` and `--strict` turns that refusal
into a failed build.

## What is where

Each folder below that holds pages has its own `README.md`, which lists every page in it with a line on what it is for.

| Path | For | Holds |
|---|---|---|
| `index.md` | a new reader | the landing page: what miri-py is, and the first command to run |
| `install.md` | anyone installing | the three installable parts and how to get each. **Authoritative on installation**, including the fact that miri-py is not on PyPI |
| [`guides/`](guides/README.md) | people using miri-py | task guides, each named for the job it does. `guides/index.md` is the overview |
| [`house-rules/`](house-rules/README.md) | people using house-rules | a symlink per page to the guide the house-rules wheel ships, and a README that links each one |
| [`development/`](development/README.md) | contributors | working on miri-py itself: environment, adding a check, where metadata is written |
| [`project/`](project/README.md) | contributors | how the thing is built. `architecture.md` for the pipelines, `directory-structure.md` for the repository map |
| [`validation/`](validation/README.md) | us | a draft experiment protocol, marked draft and not frozen |
| `assets/`, `stylesheets/`, `javascripts/` | the site | logo, theme CSS, diagram rendering |

## Which page wins

Several pages necessarily state the same facts. When they disagree, these are
the ones to trust and fix the others against:

| Question | Authority |
|---|---|
| Installation and availability | `install.md` |
| What the repository contains | `project/directory-structure.md` |
| How the two pipelines fit together | `project/architecture.md` |
| Reading a score or a report | `guides/read-the-report.md` |

Check counts, versions and check ids are the exception: no page here is the
authority on those. They come from
`miri_py.features.score.get_registry().active()` and move every release, so a
number written on a page is a copy that will go stale. Tests pin the copies
that exist.

The repository `README.md` is the entry point for someone who has not decided
to use miri-py yet. It overlaps these pages on purpose and should stay the
shorter of the two wherever it does.

## Working on these pages

Every page is checked with arghos before it ships, and the nav in `mkdocs.yml`
must reach it. Load the `prose-check` skill for the thresholds and the house
writing rules, and `docs-site-check` before auditing or reworking the site.

```bash
poetry run mkdocs serve                                   # read it as a reader
poetry run mkdocs build --strict --site-dir .tmp/docs-site # broken links and nav fail the build
arghos lint --ban-em-dash --allow harness docs
```

A page added without a nav entry fails `--strict`. A page that is deliberately
not on the site belongs in `exclude_docs`, like this one.

Rerun any command a page shows after changing it, and paste the real output.
Never adjust a number, a version or a check id to make a sentence read better.
