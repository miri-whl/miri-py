Each page in this folder is a symlink to a page the house-rules wheel ships, in
[house-rules/src/house_rules/docs/](../../house-rules/src/house_rules/docs/). The docs site follows the link and shows
the page. GitHub shows the link itself, so open a page from the table below, or click the path GitHub shows.

The wheel's copy is the only copy, so the installed package, `house-rules rules <id>` and the site always show the
same text. Edit a page where the wheel keeps it. `tests/unit/test_docs_site_house_rules.py` fails when a wheel page has
no link here, or a page here is a copy instead of a link.

| Page | Read it to |
|---|---|
| [index](../../house-rules/src/house_rules/docs/index.md) | learn what house-rules does and how a ceiling works |
| [getting-started](../../house-rules/src/house_rules/docs/getting-started.md) | install it in a repo and run the first check |
| [commands](../../house-rules/src/house_rules/docs/commands.md) | look up each command and its flags |
| [configuration](../../house-rules/src/house_rules/docs/configuration.md) | set ceilings, paths and local rules in `house-rules.toml` |
| [rules](../../house-rules/src/house_rules/docs/rules.md) | see the ten shipped rules, with a page for each |
| [local-rules](../../house-rules/src/house_rules/docs/local-rules.md) | write a rule that only one repo needs, in `.house-rules/` |
| [ignore-comments](../../house-rules/src/house_rules/docs/ignore-comments.md) | mark a site that breaks a rule on purpose |
| [claude-code-hooks](../../house-rules/src/house_rules/docs/claude-code-hooks.md) | check each file as Claude Code edits it, and list new findings when it stops |
| [refactor](../../house-rules/src/house_rules/docs/refactor/index.md) | find what uses a name, and move a file with its imports fixed |
| [the refactoring cycle](../../house-rules/src/house_rules/docs/refactor/cycle.md) | choose a refactor, and prove that it changed nothing else |
| [serena](../../house-rules/src/house_rules/docs/serena/index.md) | let Claude Code edit Python by symbol, set up the same way for everyone |
| [Serena's limits](../../house-rules/src/house_rules/docs/serena/limits.md) | know which callers it misses, and which tool finds them |
| [upgrading](../../house-rules/src/house_rules/docs/upgrading.md) | move to a release that adds or widens a rule |
| [troubleshooting](../../house-rules/src/house_rules/docs/troubleshooting.md) | read an error and fix its cause |
| [api_reference](../../house-rules/src/house_rules/docs/api_reference.md) | call the four steps of a check from a script |

## One page per rule

The `rules` entry here is a symlink to the folder of rule pages. Each page says what
the rule finds, why it exists and how to fix a finding, with a drawing of the calls the bad value travels through.

| Rule | Finds |
|---|---|
| [bare-container-annotation](../../house-rules/src/house_rules/docs/rules/bare-container-annotation.md) | a container in an annotation with no parameters, such as `-> dict` |
| [any-in-annotation](../../house-rules/src/house_rules/docs/rules/any-in-annotation.md) | an annotation that names `Any` or `object` |
| [raw-json-dict](../../house-rules/src/house_rules/docs/rules/raw-json-dict.md) | a `dict[str, Any]` or another raw JSON dict written out |
| [isinstance-shape-test](../../house-rules/src/house_rules/docs/rules/isinstance-shape-test.md) | `isinstance(x, dict)` or `isinstance(x, list)` |
| [enum-no-str-alias](../../house-rules/src/house_rules/docs/rules/enum-no-str-alias.md) | a `str` constant set to an enum member |
| [nested-if-in-loop](../../house-rules/src/house_rules/docs/rules/nested-if-in-loop.md) | an `if` three deep inside a loop |
| [record-spill](../../house-rules/src/house_rules/docs/rules/record-spill.md) | a call that passes two or more fields of one object as separate arguments |
| [tuple-record](../../house-rules/src/house_rules/docs/rules/tuple-record.md) | a tuple type with two or more places, such as `tuple[int, str]` |
| [state-compare](../../house-rules/src/house_rules/docs/rules/state-compare.md) | a `status`, `state` or `phase` compared with an enum member from outside its holder |
| [state-write](../../house-rules/src/house_rules/docs/rules/state-write.md) | a `status`, `state` or `phase` set from outside its holder |

How miri-py itself runs house-rules, and the plan it was built from, are in
[project/house-rules/](../project/house-rules/explained.md).
