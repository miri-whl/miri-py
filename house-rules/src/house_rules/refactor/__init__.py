"""Refactoring commands, answered by Pyrefly.

`house-rules refactor tree`, `uses` and `move` start Pyrefly on the repo, ask it
one question and stop it. They need the `refactor` extra, which installs Pyrefly
and click: the rules themselves need neither.

- `wire` holds the messages, as frozen dataclasses, and the one place that turns
  them into JSON and back.
- `server` runs Pyrefly.
- `source` reads and rewrites a file's text.
- `actions` holds the three questions and their results.
- `cli` is the command line.
"""
