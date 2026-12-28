---
name: serena-refactor
description: "Find, edit, rename, move or delete Python code in this repo through Serena's symbol tools instead of grep, Read and sed. Use for any refactor of existing Python code, when asking what calls a function or whether anything still uses it, before deleting code, and when the user mentions Serena or asks to cycle on refactoring."
---

<!-- Shipped by house-rules. `house-rules serena init --update` replaces this file, so keep notes about this repo in
     the `initial_prompt` of .serena/project.yml. -->

# Refactor Python with Serena

Serena answers questions about symbols: where a function is defined, what calls it, what a class holds. Grep only
sees text, so it can't say which class an attribute such as `.failed` belongs to.

`house-rules` below means the repo's own copy, such as `.venv/bin/house-rules` or `poetry run house-rules`.

## 1. Check that Serena works (once per session)

1. Load the tools: `mcp__serena__initial_instructions`, then `mcp__serena__serena_repl` with the session id it gives.
2. Confirm that the active project is the folder you are working in. A sub-agent in a git worktree can inherit a
   Serena that serves the main checkout. If the folders differ, use your own tools and say so in your report.
3. Ask for a caller you know exists. The `[serena]` table in `house-rules.toml` names one:

```python
s.lsp.find_referencing_symbols("<method>", "<file>")
```

An empty answer means that Serena's analyser can't resolve the installed packages. It then misses callers without an
error. You can still read and edit through Serena, but don't trust it about callers. If `house-rules serena check`
passes and this call is still empty, your session's Serena is older than the setup: ask the user to restart it.

## 2. Which tool for which job

| You want to | Use |
|---|---|
| Rename or delete code | Serena, then `git grep` for the name |
| Move a file | `house-rules refactor move OLD NEW`, then again with `--apply` |
| See the classes built on a class | `house-rules refactor tree FILE CLASS` |
| Find the users of a common name, such as `failed` | Serena |
| Find calls that go through a protocol or a mixin | `house-rules refactor uses FILE Class/method` |
| Take a quick look, or find a unique name | grep |
| Find a constant, or a name in Markdown, YAML or a template | grep |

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

Put several questions in one call. The REPL runs Python, so loop over the functions and return only the lines you
need. To get only the files that use a name, return
`{r.symbol.relative_path for r in s.lsp.find_referencing_symbols(name, path).references}`. Serena counts lines from
0, so add 1 before you cite one.

Don't change existing Python code with `sed`, a script or `Edit` when a Serena call does the job. If you have to,
say why.

## 3. The cycle

One pattern, one commit.

1. **Pick.** Take a pattern that repeats, from `house-rules check --all`, or the target the user names.
2. **Map.** Read the bodies of every site, and the class that should own the answer. List the callers, and the places
   that name the code as text. Write down what must stay the same.
3. **Record.** When the code produces output, save today's output for real inputs. Check that the runs succeeded: two
   runs that fail the same way also match.
4. **Change** it through Serena, and add or extend a test. Then run the repo's formatter, because Serena's deletes can
   leave blank lines that a format check rejects.
5. **Prove.** Compare the new output with the recording. Read `git diff`, then run the linter, the related tests and
   the repo's full checks.
6. **Lock.** Lower the ceiling in `house-rules.toml` when a count falls.

## 4. Before you delete or rename

"Serena found no callers" is not enough. Some callers name Python code as text, and Serena doesn't link them:

- templates that read an attribute;
- tests that patch by path, such as `@patch("app.report.render")`;
- settings that name a function, such as a plugin list or an entry point;
- validators, visitor methods and other code that a framework calls by its name;
- methods that a mixin borrows through a protocol;
- members that a `Protocol` requires. The class may never name the protocol, so nothing in it warns you.

Search for the bare name in every file type first:

```bash
git grep -nw "<name>"
```

Run the type checker after every delete, even when `safe_delete_symbol` says OK. It is the check that finds a member
a `Protocol` still needs.

A public name that shipped in a release also needs the owner's decision.

## Setup

`house-rules serena setup`, once per checkout. The guide's Serena page covers the rest.
