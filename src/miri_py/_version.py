"""Where this package's version comes from.

One number, one lookup.

The number lives in `pyproject.toml`, and nowhere else. The build
backend stamps it into the distribution's metadata, and that is what an
installed package reads; a development checkout that was never installed
reads the declaration itself. Either way the answer traces back to the
same line of the same file.

It used to live in two files — `pyproject.toml` and a `VERSION` file —
with nothing keeping them in step, so a release that bumped one and not
the other reported different versions depending on whether the package
happened to be installed. And three modules each ran their own
`importlib.metadata` lookup with their own fallback, one of which
answered the literal string "unknown", so an uninstalled checkout could
stamp "unknown" into a report while `miri_py.__version__` answered a
real number.

Stdlib only, and every path guarded: this is imported by
`miri_py/__init__`, so it must not require repository files and must not
pull in dependencies.
"""

from __future__ import annotations

import tomllib
from importlib.metadata import PackageNotFoundError, version
from pathlib import Path
from typing import Final

DISTRIBUTION_NAME: Final[str] = "miri-py"
PYPROJECT_FILENAME: Final[str] = "pyproject.toml"
PROJECT_TABLE: Final[str] = "project"
VERSION_KEY: Final[str] = "version"

# What a checkout with neither installed metadata nor a readable
# declaration reports. Deliberately not a plausible release number.
VERSION_UNKNOWN: Final[str] = "0.0.0"


def package_version() -> str:
    """This package's version.

    The only version lookup in this codebase. Everything that reports a
    miri-py version — `miri_py.__version__`, `VersionManager`, the lint
    report's footer — comes through here.

    Returns:
        The installed distribution's version; for a checkout that was
        never installed, the version `pyproject.toml` declares; and
        "0.0.0" when neither is available, which means the package is
        neither installed nor beside its own declaration.
    """
    try:
        return version(DISTRIBUTION_NAME)
    except PackageNotFoundError:
        pass

    pyproject = Path(__file__).resolve().parent.parent.parent / PYPROJECT_FILENAME
    try:
        with pyproject.open("rb") as handle:
            document = tomllib.load(handle)
    except (OSError, tomllib.TOMLDecodeError):
        return VERSION_UNKNOWN

    try:
        declared = document[PROJECT_TABLE][VERSION_KEY]
    except (KeyError, TypeError):
        # No version, no project table, or something there that isn't a table.
        return VERSION_UNKNOWN
    return declared if isinstance(declared, str) else VERSION_UNKNOWN
