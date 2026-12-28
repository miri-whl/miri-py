# Refactor with Pyrefly

`house-rules refactor` answers questions about code from its types, where a text search would guess. It lists what
uses a name, shows the classes built on a class, and moves a file with its imports fixed. [The refactoring
cycle](cycle.md) shows where these fit in a whole refactor.

## Install it

The commands need the `refactor` extra, which installs [Pyrefly](https://pyrefly.org) and click. The rules don't need
it. Add it to the dependency you already have, as `house-rules[refactor]`.

The repo also needs a `pyproject.toml` or a `pyrefly.toml` at its root. Pyrefly misses uses without one, so the
commands refuse to run.

## The commands

| Command | What it does |
|---|---|
| `house-rules refactor uses FILE NAME` | Lists every use of a function, a class or a `Class/method` that FILE defines |
| `house-rules refactor tree FILE CLASS` | Lists the classes built on a class, indented by generation |
| `house-rules refactor move OLD NEW [--apply]` | Moves a Python file and fixes the imports that name it |

Each one starts Pyrefly, waits until it has read the repo, asks one question and stops it.

## Move a file

1. Look at what the move would change. Nothing is written yet:

    ```
    $ house-rules refactor move src/app/shapes.py src/app/forms.py
    Would move src/app/shapes.py to src/app/forms.py
    Files with imports to fix: 1
      src/use.py
    Lines that name it as text, to check by hand: 1
      src/use.py:5: with patch("app.shapes.METRE", 2):
    Nothing changed. Add --apply to make the move.
    ```

2. Run it again with `--apply`.
3. Fix the lines it listed by hand. They name the module inside a string or a settings file, which Pyrefly doesn't
   read.
4. Run the formatter, because a longer module name can push an import past the line limit.
5. Read `git diff` and run the tests.

`move` also fixes imports inside functions. When the file changes folder, it makes the file's own relative imports
absolute. A package's file can only move into a folder that has an `__init__.py`.

## What it doesn't see

- `uses` doesn't find a name inside `__all__` or any other string. Search for the name as text before you delete or
  rename it.
- `move` leaves out the files that `exclude` names in `house-rules.toml`, so put folders of old code there.
- Neither command follows code that builds a name while it runs, such as `getattr(module, name)`.
