"""Every command module loads when it is the first thing imported.

`miri_py/cli/__init__.py` imported `main` to re-export it, and importing
`main` registers every command. While each feature's command imported
`miri_py.cli.output` or `service_bridge`, which loads that package first,
a feature's CLI module imported before anything else came back round to
itself half loaded: `features.build.cli.reporting`, `features.doctor.cli`
and `features.analyze.cli` all raised. The suite never saw it, because by
the time a test imported one of them something else had loaded `main`.
The kit moved to `core` and the package loads nothing now; this holds both.

Only a fresh interpreter reproduces the order, so each module gets one.
"""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path
from typing import Final

import pytest

PACKAGE_ROOT: Final[Path] = Path(__file__).parents[3] / "src"
FEATURES: Final[Path] = PACKAGE_ROOT / "miri_py" / "features"
IMPORT_SECONDS: Final[int] = 60


def _command_modules() -> list[str]:
    """Every module in a feature's CLI, as a dotted name.

    Returns:
        `features/<name>/cli.py` and each module under `features/<name>/cli/`.
    """
    paths = sorted(FEATURES.glob("*/cli.py")) + sorted(FEATURES.glob("*/cli/*.py"))
    names = []
    for path in paths:
        parts = path.relative_to(PACKAGE_ROOT).with_suffix("").parts
        names.append(".".join(parts).removesuffix(".__init__"))
    return names


@pytest.mark.unit
@pytest.mark.cli
@pytest.mark.parametrize("module", _command_modules())
def test_the_module_imports_in_a_fresh_interpreter(module: str) -> None:
    """Nothing else is loaded first, as when a tool or a test starts there.

    Args:
        module: The dotted name of one command module.
    """
    result = subprocess.run(
        [sys.executable, "-c", f"import {module}"],
        capture_output=True,
        text=True,
        timeout=IMPORT_SECONDS,
        check=False,
    )

    assert result.returncode == 0, result.stderr.strip().splitlines()[-1:]
