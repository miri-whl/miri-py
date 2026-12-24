# Troubleshooting

Every command except the two hooks stops on the errors below and exits 2. It prints `house-rules: ` and then the
message, whose start the first column quotes.

| Message | Cause | Fix |
|---|---|---|
| `` `ast-grep` is not installed `` | The `ast-grep` command isn't beside the Python that runs house-rules, or on `PATH`. | Install house-rules again into the same environment. On Alpine, build ast-grep from source first: it has no musllinux wheel. |
| `ast-grep failed (<code>)` | ast-grep stopped on an error, usually a local rule it can't parse. The lines after the message are ast-grep's own. | Run `ast-grep scan --rule <file>` on the rule it names, and fix the YAML. |
| `house-rules.toml: unknown key(s) ...` | A key that isn't in [Configuration](configuration.md), often a typo such as `ceiling` for `[ceilings]`. | Correct or remove the key. house-rules refuses the file, so a typo can't switch a check off. |
| `house-rules.toml: paths names ..., which does not exist` | A folder in `paths` was renamed or deleted. | Update `paths`. |
| `house-rules.toml: ceilings.<id> must be { count = <n>, revision = <n> }` | A ceiling was edited by hand into another shape. | Delete the line and run `house-rules baseline <id>`. |
| `house-rules.toml: could not rewrite ...` | `baseline` found a `[ceilings]` entry written over several lines, which it doesn't edit. | Keep each ceiling on one `id = { ... }` line. |
| `local-rules names ..., which is not a folder` | A folder in `local-rules` is missing. | Create it, or remove it from `local-rules`. |
| `<file>: keep one rule per file` | A local rule file holds several rules separated by `---`. | Split it, one file per rule. |
| `<file>: name the file <id>.yml` | A local rule file's name differs from its `id:`. | Rename the file. |
| `local rule <id> has a shipped rule's id` | A local rule reuses a shipped rule's id. | Put the shipped id in `off` and give the local rule a new id. |
| `--base <ref>: git can't find that commit here` | `check --base` names a branch, tag or commit the checkout doesn't have. A CI checkout fetches one commit by default, so the pull request's target branch is missing. | Check out with `fetch-depth: 0`, or fetch the target branch before `check`, as [Getting started](getting-started.md) shows. |
| `off names no rule: ...` | `off` lists an id that no rule has, often one a release renamed. | Remove it, or use the new id from `house-rules rules`. |

A count that rises after an upgrade, with no code change, comes from the new release, not from the code: see
[Upgrading](upgrading.md).

## `sg` runs the wrong program

The ast-grep wheel also installs a command called `sg`, and on Linux that name belongs to the shadow-utils `sg`
command. Whichever comes first on `PATH` wins. house-rules never calls `sg`, so this only affects people who type it.
Type `ast-grep` instead.

## A hook stays silent

A hook exits 0 on anything it can't judge: a file outside `paths`, settings it can't read, or ast-grep missing. The
edit hook also stays silent in a repo with no commit yet, because it has no HEAD to compare an edit with; the Stop
hook and `check` still judge every file there. Run `house-rules check` in the same folder to see the error the hook
kept to itself. [Claude Code hooks](claude-code-hooks.md)
lists every case.
