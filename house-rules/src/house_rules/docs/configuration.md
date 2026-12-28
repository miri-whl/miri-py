# Configuration

A repo keeps its settings in `house-rules.toml` at its root. house-rules finds the root by looking up from the
working folder for this file, then for a `.git` folder. A repo without the file gets the defaults: the whole repo is
scanned, with no local rules and no ceilings.

```toml
paths = ["src"]                      # what `check` scans
exclude = ["**/_generated.py"]       # files no scan reads
local-rules = [".house-rules/rules"]  # this repo's own rule folders
off = []                             # shipped rules this repo turns off

[ceilings]                           # written by `house-rules baseline`
no-print = { count = 3, revision = 1 }

[exempt]                             # findings dropped before counting
no-print = ["src/cli.py", "scripts/**"]

[hooks]
stop-also = ["poetry run mypy src"]  # run by `hook stop` after `check`

[serena]                             # the answer `serena check` expects
method = "Report/render"
file = "src/app/report.py"
caller = "src/app/cli.py"
```

## Keys

| Key | Type | Default | Meaning |
|---|---|---|---|
| `paths` | list of folders | the repo root | What `check` and `hook stop` scan, relative to the root |
| `exclude` | list of globs | none | Files no scan reads, the edit hook included |
| `local-rules` | list of folders | none | Folders holding this repo's own rules. See [Local rules](local-rules.md) |
| `off` | list of rule ids | none | Shipped rules this repo doesn't use. Naming a rule that doesn't exist is an error |
| `[ceilings]` | table | none | The most findings each rule may have, and the revision the count was taken at |
| `[exempt]` | table of lists | none | Paths or globs whose findings a rule leaves out of its count |
| `[hooks]` `stop-also` | list of commands | none | Commands the Stop hook runs after `check`. See [Claude Code hooks](claude-code-hooks.md) |
| `[serena]` | table of `method`, `file`, `caller` | none | A call that `serena check` must find. See [Set up Serena](serena/index.md) |

An unknown key is an error, so a misspelt `ceilings` can't leave every rule without a ceiling.

## Globs

`exclude` and `[exempt]` take gitignore-style globs, matched against paths relative to the repo root. `*` matches
inside one folder, and `**/` matches any number of folders, including none. A pattern with no slash matches a name
at any depth. A pattern that matches a folder matches everything inside it, so `scripts` covers `scripts/a/b.py`.

## Ceilings

Each entry reads `<rule id> = { count = N, revision = R }`. `house-rules baseline` writes them. It rewrites only the
`[ceilings]` table, line by line, so the rest of the file keeps its comments. Change a ceiling by hand only to lower
it.

An entry for a rule that no longer exists, and an `[exempt]` entry naming one, are reported as notes and don't fail
the check.

## Turning a shipped rule off

A repo can't redefine a shipped rule. To change one, list its id under `off` and write a local rule under a new id.
