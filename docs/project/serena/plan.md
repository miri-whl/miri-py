# A better refactoring cycle with Serena

**Status**: draft, written on December 27, 2026. No step has started.
**Goal**: choose refactors from evidence, make each one with the right tool, and prove that the output did not change.
**Recommendation**: improve the free setup first. Try the paid JetBrains setup once, on the folder moves planned for
after 0.14.0, and keep it only if it beats the free tools there.

## What we learned

We use Serena to read a symbol, find its callers, edit it and delete it. That covers the middle of a refactor. We
still choose the work by hand, and we have no tool that moves code between files.

Serena gets its knowledge of Python from a separate program, called a language server or analyser. Serena 2.1.0 can
use five of them for Python, and we have only used the default, pyright. We tested the other four on a scratch copy of
this repository, and some of what looked like a paid feature turned out to be free.

## Does Serena use the VS Code Python plugins?

Serena doesn't use them. It starts its own analyser and never talks to the editor. The extensions installed in VS Code
or Cursor have no effect on it.

- Pylance is Microsoft's extension, licensed for Microsoft's products, and Serena can't run it. It is built on
  pyright, the open-source analyser that Serena already runs.
- Cursor ships its own Python extension. Cursor's staff describe it as a fork of basedpyright, which Serena can run.

## What each option gives us

The first three columns are free. "Tested" means that we ran the analyser directly on the scratch copy. The JetBrains
column comes from Serena's documentation and code, and we have not tested it.

| Need | pyright (today) | basedpyright | Pyrefly | JetBrains plugin |
|---|---|---|---|---|
| Find the users of a name | Tested, works | Tested, same count as pyright | Tested, misses names in `__all__` | Yes |
| Rename everywhere | Tested, includes `__all__` | Tested, includes `__all__` | Tested, misses names in `__all__` | Yes, and in comments and text as a best effort |
| Find the classes that implement an interface | No | Tested, works | Returned nothing in our test | Yes |
| Follow a protocol to the class that provides it | Missed the calls | Missed the calls | Tested, found them | Not known |
| Show a class's family tree | No | No | Tested, works | Yes |
| Move a file and fix its imports | No | Not confirmed | Tested, works in 1.5.3 | Yes |
| Move a function or class | No | No | Tested, to a new file only | Yes, to a file we choose |
| Inline or extract code | No | No | Offered, not tested | Inline |
| Delete code along with its uses | No | No | No | Yes |
| Debugger for the agent | No | No | No | Yes |

We also tried two others. With our setup, ty and jedi each found 2 uses of `LintReport` where pyright found 68.
That rules them out for now.

### Limits on the free side

- Serena's free setup has no call for moving code or for a family tree, even when the analyser supports them. We
  would need a small script that talks to Pyrefly directly.
- The analyser's version changes the result. Serena 2.1.0 pins Pyrefly 1.2.0, which fixed the imports in 1 of 3 files when we moved
  `pointers.py`. Pyrefly 1.5.3 fixed all 3. Serena has a setting to change the version.
- None of them reads rule YAML or HTML templates, and we saw them miss names in `@patch("...")` strings. The
  `git grep` step stays, whichever tool we choose.

### What the paid side costs

- PyCharm's core features are free. Serena's plugin is paid and has a 7-day trial.
- One third-party article gives the price as $5 a month or $50 a year. We could not confirm it, so check the plugin's
  page before buying.
- PyCharm must be open on the project while Serena works.
- It can be turned on for one person in `.serena/project.local.yml`, which git ignores. Contributors would not need it.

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
functions over ruff's default complexity limit and 19 longer than 100 lines. The longest is `_render_symbols`, at 336
lines. The house rule we had been following never pointed at it.

## The new cycle

| Step | What happens | Tool |
|---|---|---|
| 1. Pick | Rank code by complexity, length, change count and unused code. Choose the top item with the owner | A report script |
| 2. Map | List callers, family tree and text references. Write down what must stay the same | Serena, Pyrefly, `git grep` |
| 3. Record | Save what the code outputs today | A script for that feature |
| 4. Change | Rename, move, split or delete with the tool that updates every use | Serena, or Pyrefly for moves |
| 5. Prove | Compare the new output with the recording, then run the gates | The same script, then the six gates |
| 6. Lock | Lower a ceiling so that the problem can't return | `house-rules.toml` |

Steps 1 and 3 are the new ones. Step 3 has already paid off: we built 144 briefs before and after a refactor and
compared them byte for byte. The first attempt reported a match only because every run on both sides had
failed with the same error, so the script must also check that the runs succeeded.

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

S1 to S3 don't depend on each other. S4 needs S2 and S3, and S6 waits for the results of S4 and S5. We tell the other
projects at S8, once the cycle has worked here.

S5 has passed its first trials. `house-rules refactor move` moved `consume/pointers.py` to another folder in a scratch
clone in about 5 seconds and fixed the import in all 4 files that use it. The consume tests passed afterwards.

### One package for the shared tools

The owner decided on December 27 that house-rules carries all the shared code tools, where it used to hold only the
ast-grep rules. arghos and wayfinder already install it from a git tag, so they get each tool when they raise the tag.

Each tool has a folder in the package and a folder of the same name in the guide:

| Code | Guide | What it holds | Status |
|---|---|---|---|
| `rules/` | `docs/rules/` | The ast-grep rules | Released |
| `refactor/` | `docs/refactor/` | `uses`, `tree` and `move`, then the ranked report (S2) | The three commands are written |
| `serena/` | `docs/serena/` | Settings, setup, the health check, the edit guard and the skill | Next |
| `mypy/` | `docs/mypy/` | The strict settings we expect, and a check that a repository has them | Later, on its own branch |

Three rules keep the package small. A tool goes in only when more than one repository needs it. A heavy tool is an
optional extra, so a plain install stays ast-grep and the rules. And we use each tool here before a release carries it
to the others.

`house-rules serena setup` will write the settings, the hook lines and the skill into a repository, which commits them.
Everyone who clones it then has them, and only Serena itself is installed per person. The guard's code stays in the
package, so a fix arrives with the next release.

mypy can't inherit settings from an installed package. `house-rules mypy` therefore checks that a repository's own
settings are at least as strict as ours, and the editor and CI keep reading that repository's file.
`scripts/isinstance_audit.py`, which asks basedpyright for real types, can move into the package on the same branch.

### The JetBrains trial

The layout plan moves `data/`, `models.py`, `report/`, `core/cli/` and `constants/` after 0.14.0. Those moves are the
best test for the paid tools, so the 7-day trial should start with them.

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
- Every claim in the JetBrains column.

## Sources

- [Serena's JetBrains plugin](https://oraios.github.io/serena/02-usage/025_jetbrains_plugin.html), and its
  [Marketplace page](https://plugins.jetbrains.com/plugin/28946-serena)
- [PyCharm editions](https://jetbrains.com/pycharm/editions)
- [Cursor's Python extension](https://forum.cursor.com/t/cursor-pyright-python-extension-information/92522), and
  [Pylance's licence in Cursor](https://forum.cursor.com/t/pylance-server-fails-to-initialize-due-to-licensing-restriction/48548)
- [The article that gives a price](https://albato.com/blog/publications/mcp-servers-for-codebase-context)
