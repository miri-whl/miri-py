"""Refactoring commands, answered by Pyrefly.

`house-rules refactor tree`, `uses`, `unused` and `move` start Pyrefly on the
repo, ask it their questions and stop it. They need the `refactor` extra, which
installs Pyrefly and click: the rules themselves need neither.
`report` needs click alone, unless it is asked for unused names too.

- `wire` holds the messages, as frozen dataclasses, and the one place that turns
  them into JSON and back.
- `server` runs Pyrefly.
- `source` reads and rewrites a file's text.
- `git` lists the repo's files and searches them.
- `actions` holds the questions of `tree`, `uses` and `move`, and their results.
- `unused` is the scan for names nothing uses, and `listing` prints it. `names`
  reads what a file defines, `mentions` where the repo writes a name, `glance`
  which uses are plain without asking, and `lineage` what a class is built on.
- `ranking` decides where to refactor first, and `report` prints it.
- `cli` is the command line.
"""
