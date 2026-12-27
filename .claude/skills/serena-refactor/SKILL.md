---
name: serena-refactor
description: "Find, edit, rename, move or delete Python code in this repo through Serena's symbol tools instead of grep, Read and sed. Use for any refactor of existing Python code, when asking what calls a function or whether anything still uses it, before deleting code, and when the user mentions Serena or asks to cycle on refactoring."
---

# Refactor Python with Serena

Serena answers questions about symbols: where a function is defined, what calls it, what a class holds. Grep only
sees text. A search for `.failed` in this repo returned 59 lines, and none of them said which class the attribute
belonged to.

## 1. Check that Serena works (once per session)

1. Load the tools: `mcp__serena__initial_instructions`, then `mcp__serena__serena_repl` with the session id it gives.
2. Confirm that the active project is the folder you are working in. A sub-agent in a git worktree can inherit a
   Serena that serves the main checkout. If the folders differ, use your own tools and say so in your report.
3. Ask for a caller you know exists. This one must not come back empty:

```python
R = "miri-framework/src/miri_framework/reporting/"
s.lsp.find_referencing_symbols("LintReport/timed", R + "lint_report.py")
```

An empty answer means that Serena's Python analyser runs outside the project's `.venv`. It then can't resolve
`pydantic` or `miri_framework`, and it misses callers without an error. The fix is in "Setup" below. Until that
call returns a result, you can still read and edit through Serena, but don't trust it about callers. If
`make serena-check` passes and this call is still empty, your session's Serena is older than the fix: restart it.

## 2. Which tool for which job

Start by picking between Serena and grep:

| You want to | Use | Why |
|---|---|---|
| Rename, move or delete code | Serena, then `git grep` for the name | Serena links real uses, and grep finds names written as text |
| Find the users of a common name, such as `failed` | Serena | Grep can't tell which class a match belongs to |
| Take a quick look, or find a unique name | grep | It is faster, and there is little to sort through |
| Find a constant, or a name in Markdown, YAML or a template | grep | These are text searches |

We measured both on December 27, 2026, by asking who uses the 123 top-level classes and functions of
`src/miri_py/linter/` from outside it. Grep took 3 seconds, and 121 of its 313 matches were comments or unrelated
names. Serena took 12 seconds and returned 186 matches. It missed 5 uses, all of them class names inside
`@patch("...")` strings.

For the Serena jobs, these are the calls:

| Job | Call |
|---|---|
| What is in this file? | `s.lsp.get_symbols_overview(path)` |
| Read one function or class | `s.lsp.find_symbol(name, relative_path=path, include_body=True)` |
| What calls it? | `s.lsp.find_referencing_symbols(name_path, path)` |
| Replace a whole function | `s.edit.replace_symbol_body` |
| Change a few lines | `s.edit.replace_content` |
| Add a method or function | `s.edit.insert_after_symbol` |
| Rename it everywhere | `s.lsp.rename_symbol` |
| Delete it if nothing uses it | `s.lsp.safe_delete_symbol`, after the text search in section 4 |
| Markdown, YAML, TOML, templates, logs | grep, Read and Edit |

Put several questions in one call. The REPL runs Python, so loop over the functions and return only the lines you
need. The full answer for eight widely used classes was 56 KB, because it quotes the code around every use. To get
only the files, return `{r.symbol.relative_path for r in s.lsp.find_referencing_symbols(name, path).references}`.
Serena counts lines from 0, so add 1 before you cite one.

Don't change existing Python code with `sed`, a script or `Edit` when a Serena call does the job. If you have to,
say why.

## 3. The loop

One pattern, one commit.

1. **Find.** Pick a pattern that repeats, from `poetry run house-rules check --all` or from the user.
2. **Read** the bodies of every site, and the class that should own the answer. Sites that look alike can read
   different classes. Look for a name the code already uses for the same question.
3. **Edit** through Serena, and add or extend a test.
4. **Check.** Read `git diff`. Run ruff and the related tests straight away. The house-rules hook checks each Serena
   edit as it lands, as it does for `Edit`.
5. **Lower the ceiling** in `house-rules.toml` when a count falls.
6. **Run the gates**, then give the owner the commit command. The owner commits.

## 4. Before you delete or rename

"Serena found no callers" is not enough. Some callers name Python code as text, and Serena doesn't link them:

- HTML templates: `report.html.j2` reads `row.failed`, which Serena reports as unused.
- Tests that patch by path: `@patch("miri_py.features.validate.service.validate.MiriValidator")`.
- Rule YAML: `binding: module:function` under `src/miri_py/features/score/engine/policy/rules`.
- `src/miri_py/_aliases.py`, which maps old module paths until 0.14.0.
- Pydantic validators and serializers, which the framework calls.
- Methods that a mixin borrows. `LifecycleSteps` called two `BriefBuilder` methods through a protocol, and Serena
  listed only the calls inside `BriefBuilder`.

Search for the bare name in every file type first:

```bash
git grep -nw "<name>"
```

A public name that shipped in a release also needs the owner's decision.

## Setup

```bash
uv tool install -p 3.13 serena-agent   # once per machine
serena init                            # once per machine
claude mcp add --scope user serena -- serena start-mcp-server --context claude-code --project-from-cwd
make serena-setup                      # once per checkout, after `make setup`
```

Then restart Serena: in VS Code or Cursor, run `Developer: Reload Window`; in a terminal, quit Claude Code and start
it again. A new chat can reuse the Serena that is already running, with its old settings. `make serena-setup` does three things:

1. It adds this checkout to `trusted_project_path_patterns` in Serena's own settings, because Serena ignores the
   analyser fix in `.serena/project.yml` for a project it doesn't trust.
2. It starts a fresh Serena and asks for a caller that is known to exist.
3. If the answer is right, it writes `.serena/enabled`, which turns on two hooks in `.claude/settings.json`.

| Hook | What it blocks |
|---|---|
| `serena-hooks remind` | The third search or code read in a row without a Serena call, then nothing for two minutes |
| `.claude/hooks/serena_python_guard.py` | `Edit`, `Write` and shell edits of a Python file that already exists |

Without `.serena/enabled` both hooks do nothing, so nobody needs Serena to work on this repo. Delete the file to turn
them off. `make serena-check` repeats step 2 on its own.

`.serena/project.yml` is shared. Personal overrides go in `.serena/project.local.yml`, which git ignores.
