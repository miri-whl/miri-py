# A better refactoring cycle with Serena

**Status**: started on December 27, 2026. S4 and S7 are done, and S3 has a first limit. S5 has worked in scratch clones, the
skill for S6 is written, and S8 has begun: the refactor commands and the Serena setup are in house-rules.
**Goal**: choose refactors from evidence, make each one with the right tool, and prove that the output did not change.
**Recommendation**: improve the free setup first. Try the paid JetBrains setup once, on the folder moves planned for
after 0.14.0, and keep it only if it beats the free tools there.

## What we learned

We use Serena to read a symbol, find its callers, edit it and delete it. That covers the middle of a refactor. We
still chose the work by hand, and had no tool that moved code between files.

Serena gets its knowledge of Python from a separate program, called a language server or analyser. Serena 2.1.0 can
use five of them for Python, and we have only used the default, pyright. We tested the other four on a scratch copy of
this repository, and some of what looked like a paid feature turned out to be free.

The guide now holds the comparison of the analysers, the uses they all miss and the paid option, in
[Serena's limits](../../house-rules/serena/limits.md).

## What we can already build

Serena runs Python inside its own tool, so one call can combine many questions. We tried two combinations.

**A family tree.** About ten lines of code listed the 10 classes built on `ResponseEnvelope` in 1.3 seconds.

**A scan for unused code.** It asked who uses each of 2,769 functions, classes and methods outside the old linter, and
took under 5 minutes:

| Result | Count |
|---|---|
| Serena found no use | 129 |
| Of those, the name appears nowhere else in the repository either | 25 |
| Left after removing 6 visitor methods that Python calls by name | 19 |
| Used only by tests | 53 |

The 19 are candidates for deletion. A person still has to check each one, because some may be public functions that
other packages call. The 53 need the same care, since some are called through an interface.

**Choosing the next refactor.** Free tools ranked our code by size, complexity and how often it changes. They found 24
functions over ruff's default complexity limit and 19 longer than 100 lines. The longest was `_render_symbols`, at 336
lines. The house rule we had been following never pointed at it, and it became the first run of the new cycle (S4).

## The new cycle

[The refactoring cycle](../../house-rules/refactor/cycle.md) in the guide holds the six steps: pick, map, record,
change, prove and lock. Picking from evidence and recording the output are the new ones. Recording has already paid
off. We built 144 briefs before and after a refactor and compared them byte for byte, and the first match turned out to
be the same error on both sides.

## The work

Each step is one commit, and each ends with something we can measure.

| Step | What we do | Done when |
|---|---|---|
| S1 | Try basedpyright as Serena's analyser | It finds at least the uses pyright finds, finds interface implementations, and `make serena-check` passes |
| S2 | Write the report for step 1 of the cycle, as a make target | One command prints the ranked list in about a minute, with the unused-code scan as a slower option |
| S3 | Add a complexity ceiling to the checks, starting at today's 24 | The gate fails when a new complex function is added |
| S4 | Run the whole cycle once, on `_render_symbols` | The printed output is unchanged and the ceiling falls |
| S5 | Try a free move with Pyrefly on one small module | Every import is right, with no hand edits beyond text references |
| S6 | Rewrite the `serena-refactor` skill around the six steps | A new session follows the cycle without being told |
| S7 | Fix the hook that counts reads of settings files and logs as code reads | Reading a YAML file no longer triggers the Serena reminder |
| S8 | Move the Serena setup, guard and skill into house-rules, then share it | One other repository completes a cycle using only the written steps |

S1 to S3 don't depend on each other. S6 waits for the results of S4 and S5. We tell the other
projects at S8, once the cycle has worked here.

S5 has passed its first trials. `house-rules refactor move` moved `consume/pointers.py` to another folder in a scratch
clone in about 5 seconds and fixed the import in all 4 files that use it. The consume tests passed afterwards.

S4 split `_render_symbols` into small functions in their own module, `consume/cli/surface.py`:

| Measure | Before | After |
|---|---|---|
| Complexity of the most complex function in the section | 33 | 4 |
| Highest complexity in the repository | 33 | 23 |

We rendered 757 briefs at two widths before and after the change, and all 1,514 outputs matched byte for byte. To
show that the comparison can fail, we broke one marker on purpose, and 726 of them changed. The same commit adds tests
for the parts of the section that the repository's own tests had missed.

The second run split `_place`, which decides which class a base name refers to. It was 221 lines long with a
complexity of 23. The code now lives in `miri_framework/mcp/placement.py`, where the highest complexity is 7. We froze
the inputs from 65 installed packages, the packages our tests build and 4,000 random ones. All 51,489 answers matched.

The cycle found three more things on the way:

- Two lines of `_place` could never run.
- Two methods on the unused list, `first_file_for` and `only_file`, did what `_place`'s helpers wrote out by hand. The
  new code calls them.
- One answer was wrong before the change and still is. When a file has several star imports, the scan dates them all by
  the first one. The test corpus now holds that case as an expected failure, and the fix gets its own commit.

Eight more functions were split the same way on December 27, and their outputs matched too. Ruff now fails on any
function over 18, the highest value left. That is only part of S3, because a new function with a complexity between 11
and 18 still passes.

### One package for the shared tools

The owner decided on December 27 that house-rules carries all the shared code tools, where it used to hold only the
ast-grep rules. arghos and wayfinder already install it from a git tag, so they get each tool when they raise the tag.

Each tool has a folder in the package and a folder of the same name in the guide:

| Code | Guide | What it holds | Status |
|---|---|---|---|
| `rules/` | `docs/rules/` | The ast-grep rules | Released |
| `refactor/` | `docs/refactor/` | `uses`, `tree` and `move`, then the ranked report (S2) | The three commands are written |
| `serena/` | `docs/serena/` | Settings, setup, the health check, the two hooks and the skill | Written, and used here |
| `mypy/` | `docs/mypy/` | The strict settings we expect, and a check that a repository has them | Later, on its own branch |

Three rules keep the package small. A tool goes in only when more than one repository needs it. A heavy tool is an
optional extra, so a plain install stays ast-grep and the rules. And we use each tool here before a release carries it
to the others.

The Serena setup has two halves. `house-rules serena init` writes the shared files once per repository, which commits
them, and `house-rules serena setup` prepares each checkout. The hooks' code stays in the package, so a fix arrives with
the next release. [Set up Serena](../../house-rules/serena/index.md) has the steps.

mypy can't inherit settings from an installed package. `house-rules mypy` therefore checks that a repository's own
settings are at least as strict as ours, and the editor and CI keep reading that repository's file.
`scripts/isinstance_audit.py`, which asks basedpyright for real types, can move into the package on the same branch.

### The JetBrains trial

The layout plan moves `data/`, `models.py`, `report/`, `core/cli/` and `constants/` after 0.14.0. Those moves are the
best test for the paid tools, so the 7-day trial should start with them.

The plugin is paid. One third-party article gives the price as $5 a month or $50 a year, which we could not confirm,
so check the plugin's page before buying.

1. Move one folder with the free tools and one of a similar size with JetBrains.
2. For each, count the imports fixed by hand, the text references missed and the time taken.
3. Buy it only if JetBrains needs less repair work. If S5 already gives clean moves, skip the trial.

## Decisions for the owner

| Question | Recommendation |
|---|---|
| Which analyser should be the default? | basedpyright, if S1 passes. This repository already uses it as a type check |
| Should Pyrefly be used as well? | Yes, for maps and moves. Don't use it for renames until it handles `__all__` |
| Should we pay for JetBrains now? | No. Decide after S5 and the trial |
| Can unused code be deleted as we find it? | Yes for private code. Public names need the owner's approval first |

## What we have not tested

- Any of these analysers running inside Serena, apart from pyright. We ran them directly.
- Every claim about the JetBrains plugin.

## Sources

- [Serena's JetBrains plugin](https://oraios.github.io/serena/02-usage/025_jetbrains_plugin.html), and its
  [Marketplace page](https://plugins.jetbrains.com/plugin/28946-serena)
- [PyCharm editions](https://jetbrains.com/pycharm/editions)
- [Cursor's Python extension](https://forum.cursor.com/t/cursor-pyright-python-extension-information/92522), and
  [Pylance's licence in Cursor](https://forum.cursor.com/t/pylance-server-fails-to-initialize-due-to-licensing-restriction/48548)
- [The article that gives a price](https://albato.com/blog/publications/mcp-servers-for-codebase-context)
