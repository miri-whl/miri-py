# Serena's limits

Serena takes its knowledge of Python from a separate program, called a language server or analyser. Its answers
depend on that program. This page describes Serena 2.1.0.

## It doesn't use your editor's extensions

Serena starts its own analyser and never talks to the editor, so the Python extensions in VS Code or Cursor have no
effect on it. Pylance can't be used at all, because its license covers only Microsoft's products. Serena's default
analyser is pyright, the open-source program that Pylance is built on.

## What each analyser can do

We ran each analyser directly on one repo in December 2026, outside Serena. "Yes" means that it worked there.

| Need | pyright (default) | basedpyright | Pyrefly 1.5.3 |
|---|---|---|---|
| Find the uses of a name | Yes | Yes | Yes, except names in `__all__` |
| Rename everywhere | Yes | Yes | Yes, except names in `__all__` |
| Find the classes that implement an interface | No | Yes | Found none |
| Find calls that go through a protocol | Missed them | Missed them | Yes |
| Show a class's family tree | No | No | Yes |
| Move a file and fix its imports | No | Not confirmed | Yes |

ty and jedi each found 2 uses of a class where pyright found 68, which rules them out for now.

Serena has no call for a family tree or for a move, even with an analyser that supports them. That is why
[`house-rules refactor`](../refactor/index.md) talks to Pyrefly directly.

## What every analyser misses

Some callers name Python code as text. An analyser doesn't read text, so it reports the code as unused:

- templates that read an attribute;
- tests that patch by path, such as `@patch("app.report.render")`;
- settings that name a function, such as a plugin list or an entry point;
- validators, visitor methods and other code that a framework calls by its name.

Search for the name in every file type before you delete or rename it:

```bash
git grep -nw "<name>"
```

## A delete that a protocol breaks

A class can satisfy a `Protocol` without naming it. When a member is used only through the protocol, Serena finds no
caller, and `safe_delete_symbol` removes it and answers OK. This happened in one project: Serena deleted a property
that a protocol required, and mypy caught it.

Run the type checker after every delete. Before one, `house-rules refactor uses FILE Class/member` can find the calls
that go through a protocol.

## The paid option

Serena can use PyCharm in place of an analyser, through a paid JetBrains plugin with a 7-day trial. PyCharm must be
open on the project while Serena works. According to Serena's documentation, the plugin adds moving a function to a
file you choose, inlining, deleting code along with its uses, and a debugger. We have not tested it.

One person can turn it on for themselves in `.serena/project.local.yml`, which git ignores.
