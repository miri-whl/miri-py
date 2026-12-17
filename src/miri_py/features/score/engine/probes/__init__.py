"""Probe modules executed inside the child process.

Each probe is run by `subprocess_runner.run_probe`, which ships the
module's own source to the child and calls its `main` there with
JSON-decoded arguments. `main` prints exactly one JSON document to
stdout; the calling check parses that and nothing else.

These were f-strings holding Python source until the probes were
measured: ruff, ruff format and mypy had never seen either of them, both
were unformatted, one carried three untyped defs, and one held a live
`TypeError` that made MIRI-PY-036 fail every wheel shipping a namespace
package. Every brace also had to be doubled by hand. As modules they are
formatted, linted, typed and importable by a test.

Two rules hold for anything added here, both enforced by
`tests/unit/linter/checks/test_probes.py`:

1. **Standard library only.** A probe runs with the target wheel first on
   `sys.path`, so importing `miri_py` would resolve against the wheel
   under analysis. Constants a probe shares with the package are spelled
   again here and pinned equal by that test.
2. **No import-time side effects.** The module is imported in-process by
   tests and by this package; all work belongs inside `main`.
"""

from __future__ import annotations

from miri_py.features.score.engine.probes import discovery_apis as discovery_apis
from miri_py.features.score.engine.probes import runtime_warnings as runtime_warnings
