# Changelog

What each release of house-rules changed, newest first. [Upgrading](src/house_rules/docs/upgrading.md) says how a
release can change what `check` counts.

**0.4.0**, prepared on January 2, 2027. It fixes what the first refactor in another repo found, adds commands that
find refactoring work, and adds a rule, `tuple-record`, so `check` fails until a repo runs
`house-rules baseline tuple-record` and commits the ceiling. No other rule finds more, so every other revision stays
the same.

- New rule, `tuple-record`, a warning at revision 1: a tuple type with two or more places, such as `tuple[int, str]`.
  It leaves alone a sequence such as `tuple[Path, ...]` and a tuple that is the key of a mapping.
- `check` and `hook edit` no longer count an ignore comment that a Python string only quotes, such as a docstring that
  explains the comment.
- New command, `house-rules refactor unused [PATHS] [--json]`: list the functions, methods, classes and constants that
  nothing uses. Names that only tests use, that are exported but never called, or that a template or a settings file
  names as text are listed apart. It deletes nothing.
- New command, `house-rules refactor report [--unused] [--json]`: rank the files to refactor first by their findings,
  their complex functions and their length, with the reasons under each.
- New command, `house-rules refactor outside [--top N] [--json]`: list the dataclasses, models and enums whose logic is
  written outside them, with each calculation and the functions that write it. It reports, and holds no ceiling.
- New rule, `complex-function`, which is off unless a repo adds a `[complexity]` table with a `threshold` to
  `house-rules.toml`. It holds the number of functions above that complexity at a ceiling, as every other rule holds its
  count. Nothing changes for a repo without the table, and no other rule's revision moves.
- `raw-json-dict` says what to do about an alias that is too wide: change its definition and keep its name at every use.
  It finds the same places as before, so its revision stays at 1.
- The skill and the guide say to run the type checker after every delete, because Serena can delete a member that a
  `Protocol` requires, and to run the formatter after Serena's edits. Run `house-rules serena init --update` to get
  the new skill.
- `serena init` adds every missing line to a `.serena/.gitignore` that Serena wrote first. It used to add only
  `/enabled`, which left `/memories` out.
- `serena check` says when Serena's settings don't trust the checkout. It used to pass before `setup` without a word.
- `serena setup` accepts a trusted pattern such as `/work/**`, where it used to add the checkout a second time.
- The guide and `setup` say what to try when a resumed chat has no Serena tools.

**0.3.0**, prepared on December 27, 2026. It adds commands and changes no rule, so every revision stays the same and no
ceiling goes stale. A plain install is as small as before, because the new commands sit behind extras.

- New commands, `house-rules refactor uses`, `tree` and `move`: find every use of a name, list the classes built on a
  class, and move a file with its imports fixed. They need the new `refactor` extra, which installs Pyrefly and click.
- New commands, `house-rules serena init`, `setup` and `check`: give every repo the same Serena setup, two Claude Code
  hooks and a skill, and prove that Serena finds a call named in the new `[serena]` table. They need the new `serena`
  extra.
- `hook edit` judges tools that name no file, such as Serena's REPL: it checks each file that differs from HEAD and
  was written in the last 60 seconds. Add the tool's name to the hook's `matcher` to use it.

**0.2.0**, tagged `house-rules-v0.2.0` on December 26, 2026. It adds two rules, `state-compare` and `state-write`, so `check` fails
until a repo runs `house-rules baseline` for each and commits the ceilings. No other rule finds more than in 0.1.2,
so every revision stays at 1 and no other ceiling goes stale.

- New rule, `state-compare`, a warning at revision 1: a `status`, `state` or `phase` read off another object and
  compared with an enum member, tested against a literal set of members, or used as the subject of a `match`, such as
  `job.status in {Status.DONE, Status.FAILED}`. Each copy restates the enum's states, so a state added later is
  missed where nobody looked. The fix is a predicate on the enum or the holder. The holder asking its own state is
  where that predicate lives, so it doesn't count.
- New rule, `state-write`, a warning at revision 1: the same fields set from outside the holder, by assignment,
  `object.__setattr__`, `setattr`, `replace` or `model_copy(update=...)`. The write skips the holder's transition and
  whatever goes with the move. The holder setting or copying its own state doesn't count.
- `record-spill` skips a pair of arguments whose two fields are both pathlib path parts (`parent`, `name`, `stem`,
  `suffix`, `parts` and the like), such as `make_archive(..., root_dir=out.parent, base_dir=out.name)`. A path split
  for a callee that needs its parts is not a record taken apart. A pair with one ordinary field, such as
  `Person(p.name, p.age)`, still counts. The rule finds less, so its revision stays at 1.

**0.1.2**, tagged `house-rules-v0.1.2` on December 26, 2026. `record-spill` finds less than in 0.1.1, so its revision stays at 1 and
no ceiling goes stale. A repo whose count falls sees `check` say to lower its ceiling.

- `record-spill` skips a classmethod's `cls(...)` whatever the method is named. 0.1.1 skipped a copy only inside a
  function named `from_*`, so a repo that names its constructors `of`, `load` or `at` had each of them counted.
  `from_*` still covers plain functions and copies into another class.
- The `record-spill` note says how a repo that allows no ignore comments handles a call into code it doesn't own: it
  lists the module whose job is that boundary under `[exempt]` in `house-rules.toml`.

**0.1.1**, tagged `house-rules-v0.1.1` on December 26, 2026. It adds one rule, `record-spill`, so `check` fails until
a repo runs `house-rules baseline record-spill` and commits the ceiling. No other rule finds more than in 0.1.0, so
every revision stays at 1 and no other ceiling goes stale. A count can fall, and `check` then says to lower its
ceiling.

- New rule, `record-spill`, a warning at revision 1: a call that passes two or more fields of one object as separate
  arguments, such as `distance_m(a.lat, a.lon, b.lat, b.lon)` or `Anchor(x=offset.east_m, y=offset.north_m)`. The
  values a record kept together under names become positions, and two of one type can be swapped with no error. It
  skips owners that are rarely records, logging, formatting and collection calls, and the copy inside a `from_*`
  constructor, where its note says the copy belongs.
- The bug box in each rule's drawing is white inside a red border. Its pale red fill read as pink.

- `any-in-annotation` leaves a plain `object` alone where Python fixes the type: `*args` and `**kwargs` under any
  name, the value an enum's `_missing_` is handed, and the input and return of a Pydantic `field_validator` or
  `model_validator` with `mode="before"`. `Any` in those places is still a finding, and so is `object | None`.
- The Stop hook lists only the findings of a failing rule that HEAD's copy of their file lacks, as `check --base HEAD`
  does. It listed every finding of the rule before.
- Each shipped rule has a page of its own in the guide, `docs/rules/<id>.md`, with a drawing of the call path the
  bug it stops travels. The pages, the drawings and the index, [The shipped rules](src/house_rules/docs/rules.md), are
  rendered from each rule's YAML and its tests, so the examples are the cases each rule is tested on, and a test
  checks that each drawing's flagged code is flagged and its fix isn't. Each rule's `note` holds the fix its page
  shows.
- New: `house-rules check --all` lists every finding that counts, sorted by file and line.
- A repo's own rules go in `.house-rules/rules/`, committed, with their tests in `.house-rules/rule-tests/`, and
  `house-rules.toml` stays at the root with `local-rules = [".house-rules/rules"]`. `config` now writes into
  `.house-rules/build/`, which ignores itself with a header naming house-rules. It removes the bare `*` `.gitignore`
  and the merged `sgconfig.yml` that 0.1.0 wrote into `.house-rules/` itself, matching their exact text, and `check`
  notes them while they remain. A repo that keeps its local rules elsewhere changes nothing.
- New: `house-rules rules <id>` prints a rule's page from the guide in the wheel, or a local rule's own file. The
  listing ends with a line that names it, and a failing `check` names it for each rule above its ceiling.

**0.1.0**, tagged `house-rules-v0.1.0` on December 24, 2026. The first release, with ast-grep 0.51.4 pinned.

- Six rules for Python, each at revision 1: `bare-container-annotation`, `any-in-annotation`, `raw-json-dict`,
  `isinstance-shape-test` and `enum-no-str-alias` as errors, and `nested-if-in-loop` as a warning.
- The runner holds each rule at the ceiling a repo records in `house-rules.toml`. `check` judges the counts, and
  `--base REF` marks only the findings REF lacks. `baseline` records a count, `rules` lists every rule, and `config`
  writes the merged config for an editor.
- A repo's own rules go in a folder that `local-rules` names, and `# ast-grep-ignore: <id>` marks a deliberate site.
- `hook edit` and `hook stop` are the Claude Code hooks: the first blocks an edit that raised a count in its file,
  and the second runs the whole check when a turn ends.
