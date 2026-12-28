# house-rules

house-rules holds a repo's Python code to a shared set of ast-grep rules. It counts what each rule finds and fails when
a count rises above the ceiling the repo recorded in `house-rules.toml`. A repo can therefore adopt a rule it already
breaks: today's count becomes the ceiling, and from then on the count may fall but never rise.

This page is for engineers adopting the package in another repo. The full user guide ships inside the wheel, in
[`src/house_rules/docs/`](src/house_rules/docs/README.md), and each section below points to its page there. It lives
inside the package rather than in a top-level `docs/` folder because the wheel has to carry it: `house-rules rules <id>`
prints a page from the installed package, and the MIRI Standard's check MIRI-PY-037 wants `docs/` inside the import
package.

## Documentation

| Page | Read it to |
|---|---|
| [Getting started](src/house_rules/docs/getting-started.md) | Install house-rules, record the first ceilings, and call it from CI |
| [The shipped rules](src/house_rules/docs/rules.md) | See each shipped rule's page: why it exists, with a drawing of the bug it stops, what it finds and how to fix a finding |
| [Configuration](src/house_rules/docs/configuration.md) | Learn every key of `house-rules.toml` |
| [Commands](src/house_rules/docs/commands.md) | Look up `check`, `baseline`, `rules`, `config` and their exit codes |
| [Ignore comments](src/house_rules/docs/ignore-comments.md) | Mark a site that breaks a rule on purpose |
| [Local rules](src/house_rules/docs/local-rules.md) | Write a rule only your repo uses |
| [Claude Code hooks](src/house_rules/docs/claude-code-hooks.md) | Check each edit Claude Code makes, and each turn it ends |
| [Upgrading](src/house_rules/docs/upgrading.md) | Move to a release that adds or changes a rule |
| [Troubleshooting](src/house_rules/docs/troubleshooting.md) | Read what an error means and how to clear it |
| [API reference](src/house_rules/docs/api_reference.md) | Call the runner's steps from a script of your own |

## Install

house-rules lives in a folder of miri-py, a public repository, so it installs from git with no login or token. Add
the package as a development dependency pinned to a release tag. Make that change in a PR of its own at a quiet moment, because `poetry
install` downgrades anything newer than the lock.

In a Poetry project:

```toml
[tool.poetry.group.dev.dependencies]
house-rules = {git = "https://github.com/miri-whl/miri-py.git", tag = "house-rules-v0.3.0", subdirectory = "house-rules"}
```

In a setuptools project installed with pip, in the `dev` extra:

```toml
dev = ["house-rules @ git+https://github.com/miri-whl/miri-py.git@house-rules-v0.3.0#subdirectory=house-rules"]
```

The `refactor` and `serena` commands each need an extra of the same name. In Poetry, add `extras = ["refactor",
"serena"]` to the line above. With pip, start the line with `house-rules[refactor,serena] @`.

The package needs Python 3.11 or later. It installs a pinned `ast-grep-cli`, about 9 MB on Linux. That wheel has no
musllinux build, and an Alpine image builds ast-grep from source. Once installed, `house-rules --version` and
`house-rules rules` should both run.

## Record today's counts

Create `house-rules.toml` at the repo root and name the folders to scan:

```toml
paths = ["src"]
exclude = ["**/_generated.py"]
```

Then run `house-rules baseline`. It writes each rule's current count into a `[ceilings]` table. Commit the file in its
own PR, where the reviewer sees every count on its own. [Configuration](src/house_rules/docs/configuration.md) lists the
other keys: `local-rules`, `off`, `[exempt]` and `[hooks]`.

## Call it from three places

Before each commit, from a local pre-commit hook or a `make` target, run `house-rules check`. It exits 0 on a pass, 1 on
a failure and 2 when it can't run. `house-rules check --all` lists every finding that counts, file by file.

In CI, ask for GitHub annotations, and on a pull request pass the target branch as `--base`. A rule that goes over its
ceiling then marks only the findings the pull request added, instead of every old finding of that rule. The verdict
stays the same with `--base`, and the check still fails on the same counts. Because `--base` reads the target branch,
the checkout needs its history:

```yaml
- uses: actions/checkout@v4
  with:
    fetch-depth: 0
- run: house-rules check --format github --base origin/${{ github.base_ref }}
```

On a push, where `github.base_ref` is empty, leave `--base` out.

In Claude Code, `.claude/settings.json` takes two hooks. `house-rules hook edit` is a PostToolUse hook on
`Edit|Write|MultiEdit`, and `house-rules hook stop` is a Stop hook. The edit hook blocks an edit that raises a rule's
count in the file it touched, or adds an ignore comment that names no rule. The Stop hook runs the whole check when the
turn ends, and lists the findings the turn added. [Claude Code hooks](src/house_rules/docs/claude-code-hooks.md) has
the JSON to paste.

In a Poetry project, prefix each command with `poetry run`.

## Add a rule of your own

A rule that only makes sense in your repo goes in `.house-rules/rules/`, a folder you commit and list under
`local-rules`. Each file holds one ast-grep rule and is named for its id, such as `.house-rules/rules/no-print.yml`. A local rule needs a ceiling like any
other: run `house-rules baseline <id>` after adding it. [Local rules](src/house_rules/docs/local-rules.md) shows the
layout and how to test a rule.

## Propose a shared rule

The shipped rules change only through a pull request to miri-py, and the owner of miri-py approves each one. To propose
a rule, ask the owner, with the pattern, a few lines it should and shouldn't match, and the count it gives in your repo.
A rule that only one repo needs stays in that repo's `local-rules`.

Each shipped rule's page in the guide, and its drawing, are rendered from the rule's YAML and its tests, and so is
the index, [The shipped rules](src/house_rules/docs/rules.md). A pull request that changes a rule runs
`python scripts/rule_docs.py` in this folder and commits the pages with it; a test fails until it does.

## Upgrade

A release can add a rule or widen one, and `check` fails until your ceilings record it. Each upgrade therefore gets a PR
with these steps:

1. Change the tag in the dependency line.
2. Install, and run `house-rules check`.
3. For each rule it names, run `house-rules baseline <id>`, fix the new findings, or turn the rule off with `off`.
4. Commit `house-rules.toml` with the version change.

[Upgrading](src/house_rules/docs/upgrading.md) gives the versioning rules. That page also says why the dependency pins a
tag and never a branch: a branch moves, and a rule could then change between two runs of `check` without a PR.
[CHANGELOG.md](CHANGELOG.md) says what each release changed.

## Read the guide

The guide's [index](src/house_rules/docs/index.md) lists every page, including the shipped rules, ignore comments and
troubleshooting. From an installed wheel, `python -c "import house_rules; print(house_rules.get_docs_dir())"` prints the
folder that holds the same pages.
