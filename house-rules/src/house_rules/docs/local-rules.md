# Local rules

A rule that only makes sense in one repo lives in that repo. List its folder in `house-rules.toml`:

```toml
local-rules = ["house-rules-local"]
```

## One rule per file

Each rule is an ast-grep rule file, one rule per file, and the file is named for the rule's id:

```yaml
# house-rules-local/no-print.yml
id: no-print
language: python
severity: error
message: print in library code; use logging
rule:
  pattern: print($$$ARGS)
metadata:
  revision: 1
```

house-rules reads `id`, `severity` and `metadata.revision` from each file. `revision` defaults to 1. A file holding
two rules, or named for another id, stops `check` with exit code 2.

The rest of the file is ordinary ast-grep. Its `rule`, `constraints`, `files` and `ignores` work as the
[ast-grep documentation](https://ast-grep.github.io/reference/yaml.html) describes. house-rules runs ast-grep from the
repo root, so `files` and `ignores` globs are relative to the root.

## Ids

Ids are unique across the shipped and local rules, and a local rule can't take a shipped rule's id. To replace a
shipped rule, turn it off with `off = ["<id>"]` and give the local rule a new id.

## Raising the revision

Raise `metadata.revision` when a change to the rule makes it find more: a wider pattern, or a fixed miss. `check`
then fails until someone runs `house-rules baseline <id>`, so the new count arrives in a reviewed PR. A change that
makes the rule find less keeps its revision; the count falls, and `check` says to lower the ceiling.

## Testing a local rule

ast-grep reads every YAML file under a rule folder as a rule, test files included. Keep the rules in a folder of
their own, and put the tests and an `sgconfig.yml` beside it:

```
house-rules-local/
  sgconfig.yml          ruleDirs: [rules], and testConfigs for rule-tests
  rules/no-print.yml
  rule-tests/no-print-test.yml
  rule-tests/__snapshots__/
```

`local-rules` then names the inner folder:

```toml
local-rules = ["house-rules-local/rules"]
```

The `sgconfig.yml` lists the rules folder and the tests folder:

```yaml
ruleDirs:
  - rules
testConfigs:
  - testDir: rule-tests
    snapshotDir: __snapshots__
```

A test file holds code the rule must leave alone under `valid` and code it must find under `invalid`:

```yaml
# house-rules-local/rule-tests/no-print-test.yml
id: no-print
valid:
  - "logger.info('done')"
invalid:
  - "print('done')"
```

Run `ast-grep test --config house-rules-local/sgconfig.yml`, and add `-U` once to write the snapshots. `ast-grep
test` ignores `# ast-grep-ignore` comments, so a case can't show one at work.

## Trying a rule out

Write the rule, then run `house-rules rules` to see its count before recording a ceiling. `house-rules config` writes
a merged config for one-off `ast-grep run -c .house-rules/sgconfig.yml` searches while you shape the pattern.

`python -m house_rules.examples.quickstart` builds a repo with one local rule and walks it through a ceiling.
