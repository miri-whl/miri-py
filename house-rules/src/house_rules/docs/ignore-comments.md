# Ignore comments

Some code breaks a rule on purpose: a boundary that reads raw JSON, a command-line entry point that prints. Mark the
line with ast-grep's own comment, naming the rule:

```python
def main():
    # ast-grep-ignore: no-print
    print("done")
```

The comment goes on the line above the finding, or at the end of the same line. To name several rules, separate
their ids with commas: `# ast-grep-ignore: no-print, no-assert`.

The finding is listed and not counted. ast-grep itself drops a suppressed finding without a word, so house-rules
scans each file holding the comment a second time with the comment switched off, and lists what it hid:

```
Under an ignore comment (listed, not counted):
  src/cli.py:3:5: [no-print] print in library code; use logging
```

A reviewer therefore still sees every deliberate site.

A bare `# ast-grep-ignore`, with no rule id, hides every rule on its line, including rules added later. `check` fails on it
wherever it is, and names the line:

```
src/cli.py:2: `# ast-grep-ignore` names no rule, so it hides every rule on its line. Name one: `# ast-grep-ignore: <id>`.
```

`check --format json` lists both kinds: the hidden findings under `suppressed` and the bare comments under
`bare_ignores`. A script can count a repo's deliberate sites from there without reading the text report.

The Claude Code edit hook compares counts and nothing else. An edit that adds a bare comment hides findings, the count
falls, and the edit goes through. The stop hook runs `check` when the turn ends and blocks on the bare comment there,
and CI fails on it the same way. See [Claude Code hooks](claude-code-hooks.md).

A file that breaks a rule throughout, such as the one module allowed to read raw JSON, belongs in `[exempt]` in
`house-rules.toml` rather than under a comment on every line. See [Configuration](configuration.md).

`python -m house_rules.examples.ignore_a_deliberate_site` shows both kinds of comment.
