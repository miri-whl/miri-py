"""What `miri doctor` probes for.

The two catalogues were inline lists rebuilt on every call — a list of
`(module, description)` tuples for dependencies, read positionally, and
a parallel list for external tools. Both are fixed at import time and
neither is ever mutated, so both are module-level tuples of frozen
dataclasses: the fields are named, and nothing can append to them at
runtime.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Final


@dataclass(frozen=True)
class Dependency:
    """One package the diagnostics probe for by importing it.

    Attributes:
        module: What to import.
        description: What it provides, as the report words it.
        required: Whether its absence fails the run. That is the only
            thing separating the two probe loops this replaces: a
            required dependency reports as a failure and adds an issue,
            an optional one reports as a warning and adds a
            recommendation.
    """

    module: str
    description: str
    required: bool


@dataclass(frozen=True)
class ExternalTool:
    """One command-line tool the diagnostics probe for by running it.

    Attributes:
        command: What to invoke.
        description: What it does, as the report words it.
    """

    command: str
    description: str


# Tuples, not frozensets. Iteration order is the order these appear in
# the report, and a frozenset iterates in hash order — the rows would
# shuffle between runs. A frozenset is the right container for a
# membership test; these are all ordered walks.
CORE_MODULES: Final[tuple[str, ...]] = (
    "miri_py.cli",
    "miri_py.core",
    "miri_py.linter",
    "miri_py.parsers",
    "miri_py.builders",
)

# `tomli` was listed here as optional "TOML support (Python < 3.11)".
# This project requires 3.11, where `tomllib` is in the standard library
# and the rest of the package already uses it; probing for `tomli` asked
# after a package nothing imports.
DEPENDENCIES: Final[tuple[Dependency, ...]] = (
    Dependency("click", "CLI framework", required=True),
    Dependency("rich", "Terminal formatting", required=True),
    Dependency("pydantic", "Data validation", required=True),
    Dependency("pathlib", "Path handling", required=True),
    Dependency("typing", "Type annotations", required=True),
    Dependency("yaml", "YAML support", required=False),
    Dependency("requests", "HTTP requests", required=False),
    Dependency("jinja2", "Template rendering", required=False),
)

TOOL_VERSION_FLAG: Final[str] = "--version"
TOOL_PROBE_TIMEOUT_SECONDS: Final[int] = 5

EXTERNAL_TOOLS: Final[tuple[ExternalTool, ...]] = (
    ExternalTool("pylint", "Code quality analysis"),
    ExternalTool("mypy", "Static type checking"),
    ExternalTool("ruff", "Fast Python linter"),
    ExternalTool("bandit", "Security analysis"),
    ExternalTool("radon", "Complexity analysis"),
    ExternalTool("twine", "Package validation"),
    ExternalTool("check-wheel-contents", "Wheel validation"),
    ExternalTool("pyroma", "Package quality rating"),
)
