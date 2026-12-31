# Getting started

## 1. Install it

house-rules is a development dependency. Install it from the tag of the release you want, in its own PR, because
`poetry install` downgrades anything newer than the lock.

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

Then check it runs:

```bash
house-rules --version
house-rules rules
```

`rules` lists every rule the repo sees, with its origin, state, ceiling, count and revision.

## 2. Say what to scan

Without a settings file, house-rules scans the whole repo. Most repos name their source folders instead. Create
`house-rules.toml` at the repo root:

```toml
paths = ["src"]
exclude = ["**/_generated.py"]
```

[Configuration](configuration.md) lists every key.

## 3. Record today's counts

```bash
house-rules baseline
```

This writes a ceiling for every rule that has none, at today's count, into the `[ceilings]` table. Commit
`house-rules.toml` in its own PR, so the reviewer sees each count on its own.

From now on `house-rules check` passes while every count stays at or under its ceiling. On miri-py's two source
trees, with the shipped rules alone, it prints:

```
house-rules 0.3.0: 10 rules, 10 on
  any-in-annotation: 10 of 10 (within-ceiling)
  bare-container-annotation: 34 of 34 (within-ceiling)
  enum-no-str-alias: 7 of 7 (within-ceiling)
  isinstance-shape-test: 108 of 108 (within-ceiling)
  nested-if-in-loop: 3 of 3 (within-ceiling)
  raw-json-dict: 0 of 0 (within-ceiling)
  record-spill: 45 of 45 (within-ceiling)
  state-compare: 0 of 0 (within-ceiling)
  state-write: 0 of 0 (within-ceiling)
  tuple-record: 96 of 96 (within-ceiling)
house-rules: check passed
```

[The shipped rules](rules.md) says what each rule finds and how to fix a finding.

When a count falls, `check` still passes and says to lower the ceiling with `house-rules baseline <rule id>`.

## 4. Call it from CI and before each commit

In CI, ask for GitHub annotations, which mark each finding on the PR's lines. On a pull request, add `--base` with
the target branch. A rule that goes over its ceiling then marks only the findings the pull request added. The verdict
is the same with or without `--base`. It reads the target branch, so the checkout fetches the whole history:

```yaml
- uses: actions/checkout@v4
  with:
    fetch-depth: 0
- name: House rules
  run: house-rules check --format github --base origin/${{ github.base_ref }}
```

`github.base_ref` is set only on `pull_request` events. On a push, run `house-rules check --format github` without
`--base`. [Commands](commands.md) says how `--base` decides which findings are new.

Before each commit, from a local pre-commit hook:

```yaml
- repo: local
  hooks:
    - id: house-rules
      name: house-rules
      entry: house-rules check
      language: system
      pass_filenames: false
```

In a Poetry project, prefix each command with `poetry run`.

## 5. Optional extras

- [Claude Code hooks](claude-code-hooks.md) check each edit as Claude Code makes it.
- `house-rules config` writes the merged rule config to `.house-rules/build/sgconfig.yml` for an editor's ast-grep
  extension. See [Commands](commands.md).
- Rules that only make sense in one repo go in `.house-rules/rules/`, which the repo commits and names under
  `local-rules`. See [Local rules](local-rules.md).
