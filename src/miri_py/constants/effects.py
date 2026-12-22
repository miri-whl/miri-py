"""What each command and flag does to the machine, for both fronts.

`miri --describe` publishes these as the safety annotations
(MIRI-CLI-040/041), and the producer MCP server derives each tool's
read-only and destructive hints from the same sets. They lived in
`cli/describe.py`, which the server may not import, so a second copy in
the server was the only other way to reach them; two copies of a safety
annotation are two answers to "may an agent call this unasked".
"""

from typing import Final

# Destructive flags run artifact code (`--execute`) or overwrite data:
# `--force` overwrites existing scaffold files, and `--attest` rewrites
# the built wheel in place (core/wheel_enhancer.py). `conformance
# --subject` starts another program, whose own code runs even though
# the rules call it only with --help, --describe, --version and an option
# its parser refuses; it writes nothing, so it is not mutating.
DESTRUCTIVE_FLAGS: Final[frozenset[str]] = frozenset(
    {"--execute", "--force", "--attest", "--subject"}
)
# `build` runs the project's own build backend on every run, which is
# untrusted code whatever the flags say. So does `analyze-code`: its miri
# row builds the project, and pyroma builds a source folder to read it
# (features/analyze/service/plan.py). MIRI-CLI-040 counts running a
# project's build code as destructive, whatever the command writes.
DESTRUCTIVE_COMMANDS: Final[frozenset[str]] = frozenset({"build", "analyze-code"})
# Mutating flags write a file the command would not otherwise write:
# `--output` on score, analyze-code and validate, and `mcp --log`.
MUTATING_FLAGS: Final[frozenset[str]] = frozenset(
    {"--fix-auto", "--force", "--attest", "--output", "--log"}
)
# `upgrade-metadata` is not here: it is a deprecated stub that writes
# nothing (it answers NOT_IMPLEMENTED), so calling it mutating overstated it.
MUTATING_COMMANDS: Final[frozenset[str]] = frozenset({"init", "generate", "build"})
