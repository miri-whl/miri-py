# Using MIRI metadata from the packages you depend on

Your agent reads a dependency the same way a new engineer does: by guessing from names, grepping for
examples, and sometimes calling a function that was removed two versions ago. MIRI is a standard for
packages to ship those answers inside the wheel, and `miri` is the tool that reads them.

This covers the consuming side: deciding whether to take a dependency, reading what an installed one offers,
and giving an agent direct access to it.

Nothing here executes the package you are pointing at, except where it says so.

## Install

miri-py is not on PyPI and the repository is private. Install it from GitHub, which needs read access to
`miri-whl/miri-py` and a `git` that can authenticate as you.

```bash
pip install "git+https://github.com/miri-whl/miri-py.git@main"
miri --version      # miri 0.7.2
```

## Deciding whether to depend on something

Score the wheel before you adopt it. You do not need the source, and you do not need the author's
cooperation:

```bash
pip download --no-deps some-sdk
miri score some_sdk-2.1.0-py3-none-any.whl
```

Two numbers come back. **Conformance** is how much of the checklist the wheel earned, gated on MUSTs.
**Health** is how severe what it failed actually is. A package can score well on one and badly on the other. Both
are always reported.

For something you are going to read rather than skim:

```bash
miri score some_sdk-2.1.0-py3-none-any.whl --format html -o review.html
```

That is one self-contained file: the verdict, every failing check, and a per-artifact inventory of what the
package does and does not ship. It needs no browser installed and works in CI too.

Read the verdict carefully. `UNDETERMINED` means no MUST failed and some could not be assessed. That is a
different claim from passing. A default run is offline and runs nothing, so the checks needing execution
(`MIRI-PY-015`, `035`, `036`, `040`) and the previous release (`MIRI-PY-009`, `030`, `034`, `043`) go
unmeasured until you supply more:

```bash
miri score some_sdk-2.1.0-py3-none-any.whl --execute --yes
```

`--execute` runs the package's code with your privileges. The network block is best-effort and bypassable.
Use a disposable container for a wheel you do not trust, and treat the default offline run as the normal one.

## Reading an installed package

Once a package is installed, `miri consume` reports what it offers an agent:

```bash
miri consume greeter
```

```
Surface (the package's index claims, each checked against the installed source)
  symbol                 established    where
  greet                  verified       __init__.py:6
  get_agent_metadata     verified       _miri.py:28
  list_examples          verified       _miri.py:41
```

The `established` column is the part worth having. The package *claims* a surface in its metadata, and
`miri consume` resolves every claim against the installed source. A symbol the index names and the code does
not define shows up here rather than in your traceback.

It reports and never concludes. No URL is resolved, no declared file pointer is opened, and nothing found in
the metadata is executed.

Six tasks map to the questions you actually have:

| Task | The question |
|---|---|
| `--task 3.1` | first use of a package: what is here, where do I start |
| `--task 3.2` | which symbol do I call for this |
| `--task 3.3` | how do I use this correctly |
| `--task 3.4` | what changed since the version I know |
| `--task 3.5` | is this still supported, is it safe |
| `--task 3.6` | what does this package depend on |

```bash
miri consume greeter --task 3.4        # what changed
miri consume greeter --query greet     # settle one symbol
miri consume greeter --json            # for a script
```

Every step it skipped is named, with a reason. A package that ships no migration guide produces a report
saying so rather than a silent gap.

## Giving an agent direct access

`miri mcp` serves the metadata over MCP. An agent reads it as tool calls instead of you pasting output.

```bash
claude mcp add miri-context -- miri mcp
```

Eight read-only operations over every installed package that ships `agent-metadata/`:

`miri_list_packages`, `miri_document`, `miri_api_index`, `miri_resolve`, `miri_patterns`,
`miri_lifecycle`, `miri_migration_guide`, `miri_graph`.

Read-only, import-free, and it executes nothing. `miri mcp --json` describes the surface and exits, which is
the only moment you can ask what it speaks: once it serves, stdio carries JSON-RPC.

The value is in `miri_resolve` and `miri_migration_guide`. An agent that can ask "was this symbol removed,
and what replaced it" stops writing calls against an API that no longer exists.

## What this does not give you

The score measures whether a package documents itself to the standard. That is no kind of safety verdict:
a well-documented package can still be malicious, and a 40% score can sit on perfectly good software.

It says nothing about packages that have not adopted MIRI. `miri consume` on a package with no
`agent-metadata/` reports an absence. That tells you about the metadata and nothing about the code.

It does not make execution safe. `--execute` runs the wheel's code with your privileges, and nothing about
MIRI changes what that code can do.

## Telling us what went wrong

This is an early release and you are among the first people outside the team to use it. Problems are more
useful to us than a clean run.

Open an issue on `miri-whl/miri-py` with:

```bash
miri doctor                                  # environment, and where the checks came from
miri --version
miri consume <package> --json > consume.json # or: miri score <wheel> --json > report.json
```

Worth reporting even when nothing crashed:

- A package whose score did not match your own reading of it, in either direction.
- A `miri consume` report that was accurate but did not answer the question you had.
- An MCP operation an agent asked for and could not get.
- A step on this page that did not work as written. Say which command and what it printed.

The scores and the reports are supposed to be explicable. One that is not is a defect worth hearing about.
