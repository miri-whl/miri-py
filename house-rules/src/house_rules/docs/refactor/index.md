# Refactor with Pyrefly

`house-rules refactor` answers questions about code from its types, where a text search would guess. It lists what
uses a name, finds the names nothing uses, shows the classes built on a class, and moves a file with its imports
fixed. [The refactoring cycle](cycle.md) shows where these fit in a whole refactor.

## Install it

The commands need the `refactor` extra, which installs [Pyrefly](https://pyrefly.org) and click. The rules don't need
it. Add it to the dependency you already have, as `house-rules[refactor]`.

The repo also needs a `pyproject.toml` or a `pyrefly.toml` at its root. Pyrefly misses uses without one, so the
commands refuse to run.

## The commands

| Command | What it does |
|---|---|
| `house-rules refactor uses FILE NAME` | Lists every use of a function, a class or a `Class/method` that FILE defines |
| `house-rules refactor unused [PATHS] [--json]` | Lists the functions, methods, classes and constants nothing uses |
| `house-rules refactor report [--unused] [--json]` | Ranks the files to refactor first, and says why |
| `house-rules refactor outside [--top N] [--json]` | Lists the data classes whose logic is written outside them |
| `house-rules refactor tree FILE CLASS` | Lists the classes built on a class, indented by generation |
| `house-rules refactor move OLD NEW [--apply]` | Moves a Python file and fixes the imports that name it |

`report` reads the code itself and takes a few seconds. Each of the others starts Pyrefly, waits until it has read the
repo, asks its questions and stops it.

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

## Rank where to refactor first

`refactor report` ranks the files that `check` scans, and gives the reasons under each one:

```
$ house-rules refactor report --top 2
Where to refactor first: 14 of 60 files have points, and these are the first 2.
  1. src/app/report.py  (20 points)
      +9 for findings: record-spill 6, any-in-annotation 3
      +5 for complexity above 10: load_rows 15
      +6 for length: 678 of 700 lines
  2. src/app/cli.py  (4 points)
      +4 for complexity above 10: main 14
```

A file gets one point for each house-rule finding in it, and one for each step a function's complexity is above 10.
Its length counts from 90% of the longest a file should be, with one point for each percent. The points only order the
list. Read the reasons before you choose, because a file full of small findings can matter less than one hard function.

Below the ranking, the text lists the most complex functions, the longest files, and where each rule finds the most.
These options change what it does:

| Option | Effect |
|---|---|
| `--unused` | Also runs the scan of the next section, and gives a point for each name nothing uses |
| `--max-complexity N` | The most complex a function should be. The default is the `threshold` in `house-rules.toml`, or 10 |
| `--max-lines N` | The most lines a file should have. The default is 700 |
| `--top N` | How many files the text shows. The default is 15 |
| `--json` | Prints every file with its points and reasons |

## Find logic written outside its class

A dataclass, a model or an enum often starts as plain data. Other code then works things out from its fields, and each
place writes the same expression again. `refactor outside` lists those classes, with the places:

```
$ house-rules refactor outside --top 1
12 data classes, 5 without a method

A  Logic written in several places, or taking several fields (2, 1 without a method):
src/app/scoring.py:14: dataclass Limits, no methods
  max(_.low, min(_.high, score))  in 2 functions
    src/app/linear.py:30: score_linear: max(_.low, min(_.high, score))
    src/app/tiered.py:41: score_tiered: max(_.low, min(_.high, score))
and 1 more; --top shows them
```

The `_` stands for whatever variable holds the class. Here `Limits` needs a `clamp` method.

| Grade | What it means |
|---|---|
| A | Several functions write the same calculation, one calculation combines several fields, or one function works things out from three or more of them |
| B | Something is worked out once, from one field |

ast-grep lists the fields that code calculates or compares with, and Pyrefly says which class owns each one, even where
the variable has no type. A class with methods is listed too, because its logic can be outside all the same.

Some uses don't count: asking a yes/no field, looping over one, giving one a default, and joining a path. Others need
more places before they earn an A. Three functions have to write the same lookup, such as `row.name == name`. A test for
`None` that only guards the next line has to be in six.

An enum earns an A when two functions tell the same members apart, or when three test the same one. A test through the
object that holds the member, such as `row.kind is Kind.CLASS`, counts for the class of `row`, which could have an
`is_class` method.

Read the code before you move it. On code the command had not been tuned on, about half of the A grades were false alarms,
because two callers can test the same field for reasons of their own. The command changes nothing and exits with 0
whatever it finds.

Complexity is the number of paths through a function, counted as Ruff counts it for its rule C901. A function starts at
1, and each `if`, `elif`, loop, `except` and `case` adds 1. To keep the number of complex functions from growing, turn
on [the rule that holds it](../configuration.md#hold-the-number-of-complex-functions).

## Find what nothing uses

`refactor unused` judges the names that PATHS define, or the `paths` of `house-rules.toml` when you give none. It
looks for uses in the whole repo. A repo of 430 source files and 5,200 names takes about 40 seconds.

```
$ house-rules refactor unused
11 names defined, 4 worth a look

Nothing else writes the name (1):
  private (1)
    src/app/report.py:12: constant _OLD_HEADER

Used only by tests (1):
  public (1)
    src/app/report.py:40: function render_plain (2 places, first tests/test_report.py:3)

Named as text, or in code Pyrefly can't follow: read each place (2):
  public (2)
    src/app/checks.py:8: function check_name (1 place rules/name.yaml:4)
    src/app/report.py:55: method Row/label (3 places, first src/app/templates/row.html:9)

Not judged:
  2 decorated names, which a framework may call
```

The command deletes nothing and exits with 0 whatever it finds. The heading says how sure it is:

| Heading, and its `standing` in the JSON | What it means |
|---|---|
| Nothing else writes the name (`unused`) | No other line of any file git lists holds the word |
| Other code has the same name (`same-name`) | The word appears elsewhere, and each time Pyrefly says it is another function, class or variable |
| Used only by the names above (`used-by-unused`) | It goes when they go |
| Used only by tests (`tests-only`) | Nothing calls it but the code that tests it |
| Exported or imported, and never used here (`exported-only`) | It stands in an `__init__.py` or an `__all__`, which may be there for other repos |
| Named only in prose, comments or excluded files (`named-in-passing`) | Those lines need an edit if you delete it |
| Named as text (`named-as-text`) | A template, a settings file or a patched test path may be a real use, so read each place |

Private names come first under each heading. A class that is listed stands for its methods too.

Some names are never listed, because a caller can exist where the scan can't see it. They are dunder and visitor
methods, overrides, members a `Protocol` asks for, tests, and anything with a decorator that isn't the standard
library's own, such as a validator, a fixture or a click command. The last heading counts them. Enum members and
fields aren't judged at all.

Before you delete a public name, ask who else installs the package. The scan sees only this repo.

## What it doesn't see

- `uses` doesn't find a name inside `__all__` or any other string. Search for the name as text before you delete or
  rename it.
- `move` leaves out the files that `exclude` names in `house-rules.toml`, so put folders of old code there.
- No command follows code that builds a name while it runs, such as `getattr(module, name)`.
- `unused` leaves out a function that is defined inside another one, and a module variable whose name isn't in
  capitals.
