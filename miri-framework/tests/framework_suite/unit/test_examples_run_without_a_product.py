"""The framework's shipped examples run with no product configured.

`conformance_score` once asked for the product's policy on every call. A caller
that scores its own registry has no policy, so the shipped example crashed. The
rest of this suite missed it, because it runs with a product already configured.
"""

import subprocess
import sys
from pathlib import Path

import pytest

from miri_framework import examples

MODULES = sorted(
    path.stem
    for path in Path(examples.__file__).parent.glob("*.py")
    if path.stem != "__init__"
)


@pytest.mark.unit
@pytest.mark.parametrize("module", MODULES)
def test_the_example_runs_in_a_fresh_interpreter(module: str, tmp_path: Path) -> None:
    """Each example exits 0 with nothing imported before it.

    Args:
        module: The example's module name.
        tmp_path: The folder to run it in.
    """
    run = subprocess.run(
        [sys.executable, "-m", f"{examples.__name__}.{module}"],
        cwd=tmp_path,
        capture_output=True,
        text=True,
        timeout=60,
        check=False,
    )

    assert run.returncode == 0, run.stderr[-2000:]
