"""What each command and flag does to the machine, for both fronts.

`miri --describe` publishes these as the safety annotations
(MIRI-CLI-040/041), and the producer MCP server derives each tool's
read-only and destructive hints from the same sets. They lived in
`cli/describe.py`, which the server may not import, so a second copy in
the server was the only other way to reach them; two copies of a safety
annotation are two answers to "may an agent call this unasked".
"""

from collections.abc import Mapping
from types import MappingProxyType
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
# `generate` runs no project code, but every run rewrites the
# agent-metadata documents in place and deletes a withdrawn
# `api-graph.json`, so what was there before is gone: an agent's client
# has to be told that before it lets the agent call the tool unasked.
DESTRUCTIVE_COMMANDS: Final[frozenset[str]] = frozenset(
    {"build", "analyze-code", "generate"}
)
# Mutating flags write a file the command would not otherwise write:
# `--output` on score, analyze-code and validate, and `mcp --log`.
MUTATING_FLAGS: Final[frozenset[str]] = frozenset(
    {"--fix-auto", "--force", "--attest", "--output", "--log"}
)
# Flags that write a file on one command only. `score --format pdf` and
# `--format html` write the report to a file, named after the wheel when
# `--output` names none; on other commands `--format` only picks what is
# printed. The mark sits on the flag: score's own run writes nothing,
# so the command stays out of MUTATING_COMMANDS.
MUTATING_COMMAND_FLAGS: Final[Mapping[str, frozenset[str]]] = MappingProxyType(
    {"score": frozenset({"--format"})}
)
# `upgrade-metadata` is not here: it is a deprecated stub that writes
# nothing (it answers NOT_IMPLEMENTED), so calling it mutating overstated it.
MUTATING_COMMANDS: Final[frozenset[str]] = frozenset({"init", "generate", "build"})

# Reach (describe-v2's `open_world`, which MIRI-CLI-041 reads): a command
# here reaches the network on its own. `check-update` asks GitHub for the
# latest release. `build` runs `python -m build`, whose isolated
# environment installs the build backend from the package index, and
# `analyze-code` builds the project with `pip wheel`, which resolves from
# the index too. `serve` answers tools that reach out (`check_update`,
# `score` with `network`), and `conformance` runs the subject's own
# `check-update`. `score --execute` blocks sockets in its child, so it
# stays local.
OPEN_WORLD_COMMANDS: Final[frozenset[str]] = frozenset(
    {"check-update", "build", "analyze-code", "serve", "conformance"}
)
# `--network` on score and conformance lets the run fetch what a package
# or a subject points at.
OPEN_WORLD_FLAGS: Final[frozenset[str]] = frozenset({"--network"})
# No command calls a language model (describe-v2's `uses_model`). Stated
# as an empty set so each command says false rather than leaving it out.
MODEL_COMMANDS: Final[frozenset[str]] = frozenset()
