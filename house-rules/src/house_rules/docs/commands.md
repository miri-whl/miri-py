# Commands

Every command runs from anywhere inside the repo. It finds the root through `house-rules.toml`, or else `.git`.

## `house-rules check [--format text|github|json] [--base REF | --all]`

Scans the configured paths with the shipped and local rules, counts the findings of each rule, and judges each count
against its ceiling.

It fails when:

- a rule's count is above its ceiling;
- a rule that is on has no ceiling;
- a rule's revision is newer or older than the revision its ceiling was recorded at;
- a bare `# ast-grep-ignore` comment names no rule.

It passes when every count is at or under its ceiling. A count under its ceiling also prints how to lower it. A
finding under an ignore comment that names its rule is listed and not counted. The text lists the findings of the
rules that failed, and `--all` lists every finding that counts.

| Format | For |
|---|---|
| `text` (default) | People: one line per rule, then the findings of the rules that failed |
| `github` | CI: one GitHub Actions annotation per finding, which marks the line in the PR |
| `json` | Scripts: the whole verdict, with every rule's row, every finding, and the problems that failed it |

With no rule on, `check` runs no scan and passes.

### Only the new findings: `--base REF`

A rule that goes one over its ceiling fails with every one of its findings listed, and `--format github` marks each
of them. On a pull request that marks dozens of old lines for one new finding. With `--base REF`, `check` reads each
file that holds a finding of a failing rule as REF has it (`git show REF:./<path>`), scans that copy with the same
rules, and lists and marks only the findings the copy lacks.

To tell which findings the copy lacks, a line diff traces each unchanged line of REF's copy to its line now. A
finding on a traced line is old when REF's copy has the same match there. A finding on a line the branch wrote is
old only when REF's copy lost a match of the same rule and code somewhere else, as when a function moves. Every other
finding is new, and so is every finding in a file REF doesn't have.

The verdict doesn't change: `check` passes and fails on the same counts, and exits with the same code. `--base` only
narrows which findings the report shows. When a rule is over its ceiling and nothing is new since REF, the report
says so in a line of its own. In the JSON, `base` holds REF and `new_findings` the new findings, while `findings`
still holds them all.

REF is any branch, tag or commit git can find. In CI that is usually the pull request's target branch, which the
checkout has to fetch: see [Getting started](getting-started.md). When git can't find REF, `check` stops with exit
code 2.

### Every finding: `--all`

A check that passes lists none of its findings, and one that fails lists only those of the rules that failed. With
`--all`, the text lists every finding that counts, one line each, sorted by file and line:

```
Every finding that counts:
  src/app/models.py:12:18: [any-in-annotation] An annotation with Any or object in it says nothing about the value; give it a real type.
  src/app/models.py:40:5: [isinstance-shape-test] An isinstance test on dict or list walks raw data by hand; read it into a model where it enters.
```

These are the findings `--format json` holds under `findings`: an exempt file, an excluded file and a finding under
an ignore comment are left out. The verdict and the exit code stay the same. With `--format github`, the text after
the annotations lists every finding, and the annotations still mark only the failing rules' findings. The JSON holds
every finding already, so `--all` doesn't change it. `--all` and `--base` can't be combined: one lists every finding,
the other only the new ones.

## `house-rules baseline [RULE_ID ...]`

Writes the current count and revision of each named rule into `[ceilings]`. With no ids, it writes every rule that
has no ceiling yet. Commit the change in its own PR.

## `house-rules rules [RULE_ID]`

Lists every rule the repo sees:

```
RULE                ORIGIN  STATE  CEILING  COUNT  REVISION
no-isinstance-dict  local   on     83       83     1

For a rule's page, why it exists and how to fix a finding: house-rules rules <id>
```

`ORIGIN` is `shipped` for a rule in the wheel and `local` for one of the repo's own.

With a rule id, `rules` prints that rule's page instead: why it exists, a drawing of the bug it stops, what it finds,
how to fix a finding, and what to do when a finding is deliberate. A shipped rule's page comes from the guide in the
wheel, the same page as [The shipped rules](rules.md) links, so it runs outside a repo too. The last lines give the
page's path and its drawing's, for a reader that can open them:

```
$ house-rules rules enum-no-str-alias
# enum-no-str-alias
...
This page: .../house_rules/docs/rules/enum-no-str-alias.md
Its drawing: .../house_rules/docs/rules/enum-no-str-alias.svg
```

A local rule has no page, so `rules` prints its YAML file, which holds its message and its note on how to fix a
finding. An id no rule has exits with 2. A failing `check` names the command for each rule above its ceiling.

## `house-rules config`

Writes `.house-rules/build/sgconfig.yml`, the merged config that lists the shipped rule folder and each local one.
Point an editor's ast-grep extension at it, or run one-off searches and rewrites with
`ast-grep run -c .house-rules/build/sgconfig.yml`. `build/` carries its own `.gitignore`, so it needs no line in the
repo's, and the rest of `.house-rules/` stays committed. Run the command again after an upgrade instead of editing the
file.

house-rules 0.1.0 wrote these files into `.house-rules/` itself, including a `.gitignore` that hides the whole folder
from git. `config` removes the two files 0.1.0 wrote, matching their exact text, so a file a person wrote stays, and
`check` notes them until it does.

## `house-rules hook edit` and `house-rules hook stop`

The two Claude Code hooks. See [Claude Code hooks](claude-code-hooks.md).

## `house-rules refactor`

`refactor uses`, `refactor unused`, `refactor tree` and `refactor move` find what uses a name, list the names nothing
uses, list the classes built on a class, and move a file with its imports fixed. `refactor report` ranks the files to refactor first. They need the `refactor` extra. See [Refactor with Pyrefly](refactor/index.md).

## `house-rules serena`

`serena init` writes the files a repo shares: Serena's settings, two Claude Code hooks and a skill. `serena setup`
prepares one checkout and turns the hooks on, and `serena check` proves that Serena finds a call the repo names. They
need the `serena` extra. See [Set up Serena](serena/index.md).

## Exit codes

| Command | 0 | 1 | 2 |
|---|---|---|---|
| `check` | passed | failed | couldn't run: a settings file or rule that doesn't read, or ast-grep missing |
| `refactor` | answered | | couldn't answer, with the reason on stderr |
| `serena` | done | | couldn't go on, with the reason on stderr |
| `hook edit`, `hook stop` | nothing to report, or nothing they can judge | | blocks, with the reason on stderr |

A hook exits 0 on anything it can't judge, because a hook that fails on its own errors would block work for no
reason.
