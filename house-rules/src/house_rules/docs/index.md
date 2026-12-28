# house-rules

house-rules holds a repo's code to a set of ast-grep rules. It counts what each rule finds and fails when a count
rises above the ceiling the repo recorded. A repo can therefore adopt a rule it already breaks: today's count goes
into `house-rules.toml`, and from then on the count may fall but never rise.

The rules come from two places. The wheel ships a shared set, written once for every repo that installs it, and each
repo can add its own local rules beside them. One command checks both.

## Where to start

| Page | Read it to |
|---|---|
| [Getting started](getting-started.md) | Install house-rules, record the first ceilings, and call it from CI |
| [The shipped rules](rules.md) | See each shipped rule's page: why it exists, with a drawing of the bug it stops, what it finds and how to fix a finding |
| [Configuration](configuration.md) | Learn every key of `house-rules.toml` |
| [Commands](commands.md) | Look up `check`, `baseline`, `rules`, `config`, `refactor`, `serena` and their exit codes |
| [Ignore comments](ignore-comments.md) | Mark a site that breaks a rule on purpose |
| [Local rules](local-rules.md) | Write a rule only your repo uses |
| [Claude Code hooks](claude-code-hooks.md) | Check each edit Claude Code makes, and each turn it ends |
| [Refactor with Pyrefly](refactor/index.md) | Rank where to refactor, find what uses a name or what nothing uses, and move a file with its imports fixed |
| [The refactoring cycle](refactor/cycle.md) | Choose a refactor, and prove that it changed nothing else |
| [Set up Serena](serena/index.md) | Let Claude Code edit Python by symbol, set up the same way for everyone |
| [Serena's limits](serena/limits.md) | Know which callers it misses, and which tool finds them |
| [Upgrading](upgrading.md) | Move to a release that adds or changes a rule |
| [Troubleshooting](troubleshooting.md) | Read what an error means and how to clear it |
| [API reference](api_reference.md) | Call the runner's steps from a script of your own |

## Examples

The wheel ships three runnable examples. Each builds a small repo in a temporary folder and prints what happens:

```bash
python -m house_rules.examples.quickstart                # a rule from no ceiling, to within it, to one over
python -m house_rules.examples.ignore_a_deliberate_site  # a named ignore comment, then a bare one
python -m house_rules.examples.read_a_report_as_json     # the verdict as JSON, and a broken settings file
```

## What it needs

- Python 3.11 or later.
- For `house-rules refactor` only, the `refactor` extra. It installs Pyrefly, about 17 MB, and click.
- For `house-rules serena` only, the `serena` extra. It installs click and PyYAML. Serena itself is installed once per
  person.
- `ast-grep-cli`, pinned to one version, which house-rules installs. Its wheel is about 9 MB on Linux. There is no
  musllinux wheel, so an Alpine image builds ast-grep from source with Rust.
- The same wheel installs a command called `sg`. On Linux that name belongs to the shadow-utils `sg` command, and a
  virtualenv on `PATH` hides it. house-rules calls ast-grep only by the name `ast-grep`.
