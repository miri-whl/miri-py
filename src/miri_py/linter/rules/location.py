"""Where the rule definitions this package ships actually live.

Four call sites resolved this one directory four different ways, each
anchored on its own module's `__file__`:

    rule_execution   Path(__file__).parent.parent / BUILTIN_RULES_DIR
    loader           Path(__file__).parent / "definitions"
    schema_validator Path(__file__).parent / "definitions"
    validate_rules   Path(__file__).parent.parent / "linter" / "rules" / "definitions"

Three of them spell the directory as a bare string; one uses the
constant. They agree today, and they agree only because no module has
moved. Each is anchored to a *different* package, so a file relocated
one level would break some and not others — and every one of the four is
inside a `try` that swallows the failure, which turns "the rules
directory moved" into "this package declares no rules". A check that
never ran is indistinguishable from a check that passed.

That has already happened once here: `BUILTIN_RULES_DIR` was resolved
against a module whose depth did not match it, and the loader reported
zero rules with no error. `tests/unit/linter/rules/test_definitions_load.py`
is the regression test for it.

`importlib.resources` answers for the package that owns the data rather
than for whatever module happens to be asking, so relocating a caller
cannot move the answer.
"""

from __future__ import annotations

from importlib import resources
from pathlib import Path
from typing import Final

# The package that ships the definitions, and the directory within it.
RULES_PACKAGE: Final[str] = "miri_py.linter.rules"
DEFINITIONS_DIR_NAME: Final[str] = "definitions"


def builtin_definitions_dir() -> Path:
    """The directory holding the shipped rule definitions.

    Returns:
        The directory, whether or not it exists — callers report an
        empty or missing directory in their own terms, and this must
        not be the thing that decides a package has no rules.
    """
    return Path(str(resources.files(RULES_PACKAGE) / DEFINITIONS_DIR_NAME))
