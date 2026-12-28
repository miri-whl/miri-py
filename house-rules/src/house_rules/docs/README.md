The house-rules user guide. It ships inside the wheel, at `house_rules/docs/`, so an agent or a person can read it
from the installed package, and `house-rules rules <id>` prints a rule's page from there. That is also where the MIRI
Standard looks for a package's docs: check MIRI-PY-037 wants `docs/` inside the import package, with an API reference
and a troubleshooting page.

[index.md](index.md) is the guide's front page.

| Page | Read it to |
|---|---|
| [index.md](index.md) | learn what house-rules does and how a ceiling works |
| [getting-started.md](getting-started.md) | install it in a repo and run the first check |
| [commands.md](commands.md) | look up each command and its flags |
| [configuration.md](configuration.md) | set ceilings, paths and local rules in `house-rules.toml` |
| [rules.md](rules.md) | see every shipped rule; [rules/](rules/README.md) holds a page and a drawing for each |
| [local-rules.md](local-rules.md) | write a rule that only one repo needs, in `.house-rules/` |
| [ignore-comments.md](ignore-comments.md) | mark a site that breaks a rule on purpose |
| [claude-code-hooks.md](claude-code-hooks.md) | check each file as Claude Code edits it, and list new findings when it stops |
| [refactor/index.md](refactor/index.md) | rank where to refactor, find what uses a name or what nothing uses, and move a file with its imports fixed |
| [refactor/cycle.md](refactor/cycle.md) | choose a refactor, and prove that it changed nothing else |
| [serena/index.md](serena/index.md) | let Claude Code edit Python by symbol, set up the same way for everyone |
| [serena/limits.md](serena/limits.md) | know which callers Serena misses, and which tool finds them |
| [upgrading.md](upgrading.md) | move to a release that adds or widens a rule |
| [troubleshooting.md](troubleshooting.md) | read an error and fix its cause |
| [api_reference.md](api_reference.md) | call the four steps of a check from a script |
