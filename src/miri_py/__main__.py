"""``python -m miri_py`` — the module entry point.

Exists so a subject invocation is warning-clean: ``-m miri_py.cli.main``
imports the package first and then runs the module it already imported,
which CPython flags with a RuntimeWarning on stderr — noise on the
exact channel the CLI family's stderr checks read.
"""

from miri_py.cli.main import main

# Run unconditionally: runpy only executes this module as the entry
# point, and a bare call keeps the literal-index guard clean.
main()
