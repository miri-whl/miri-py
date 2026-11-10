"""Three regressions we shipped in 0.10.6, and the shape they share.

Reported as AC1 to AC3. Each was a case the reporter had already
confirmed working, and each gave a confident wrong constructor rather
than a missing one.

They share a shape with everything before them: a rule applied to one
statement kind and not its neighbour. Imports were read by line and
assignments were not (AC1). A re-export's source name was followed and
an alias resolution was overridden with it (AC2). A star import bound
whatever the other module defined, never asking what it exported
(AC3).

The reporter's own note on this is the part worth keeping: all three
sat among the seventy of their hundred-and-seven cases our corpus did
not hold, and two had appeared in earlier reports as PASSING. A report
tables what is broken, so copying from reports will always lag.
"""

from __future__ import annotations

import importlib
import inspect
import sys
from pathlib import Path

import pytest

from miri_framework.mcp.source import _SCANS, _scan_source

MODULES: dict[str, str] = {
    "__init__.py": "",
    "base.py": """
class Base:
    def __init__(self, client, *, timeout=1):
        self.client = client
""",
    "alt.py": """
class Base:
    def __init__(self, alt_only):
        self.alt_only = alt_only
""",
    "alt_all.py": """
__all__ = ["Unrelated"]


class Base:
    def __init__(self, alt_all_only):
        self.alt_all_only = alt_all_only


class Unrelated:
    pass
""",
    "alt_private.py": """
class _Base:
    def __init__(self, private_only):
        self.private_only = private_only
""",
    # AC1: the rebinding happens BELOW the class that reads the name.
    "ac1.py": """
from .alt import Base as Alt
from .base import Base

X = Base


class Other(X):
    pass


X = Alt
""",
    # AC2: the optional-dependency idiom, with the optional one present.
    "ac2.py": """
try:
    from pydantic import BaseModel as Base
except ImportError:
    from .alt import Base


class Other(Base):
    count: int = 0
""",
    # AC2's other half: a module this package SHOULD hold and does not.
    "ac2_internal.py": """
try:
    from .does_not_exist import Base
except ImportError:
    from .base import Base


class Other(Base):
    pass
""",
    # AC2 again: an external module the environment CANNOT satisfy.
    # Python takes the handler, and so must we.
    "ac2_missing.py": """
try:
    from definitely_not_installed_xyz import Thing as Base
except ImportError:
    from .alt import Base


class Other(Base):
    pass
""",
    # AC3: the star's module defines `Base` but exports only `Unrelated`.
    "ac3.py": """
from .base import Base
from .alt_all import *


class Other(Base):
    pass
""",
    # AC3's other half: no `__all__`, so the underscore rule applies.
    "ac3_private.py": """
from .base import Base
from .alt_private import *


class Other(Base):
    pass
""",
}


@pytest.fixture(autouse=True)
def _no_cache(monkeypatch: pytest.MonkeyPatch) -> None:
    """Parse every time, so a stored scan cannot mask a change.

    Args:
        monkeypatch: For the environment variable.
    """
    monkeypatch.setenv("MIRI_NO_SCAN_CACHE", "1")
    _SCANS.clear()


@pytest.fixture
def package(tmp_path: Path) -> Path:
    """A package carrying all three reproductions.

    Args:
        tmp_path: Per-test directory.

    Returns:
        The package directory.
    """
    root = tmp_path / "fx"
    root.mkdir()
    for name, body in MODULES.items():
        (root / name).write_text(body, encoding="utf-8")
    return root


def _live(package: Path, module: str) -> str:
    """What `inspect` says, which is the answer being checked against.

    Args:
        package: The package directory.
        module: The module holding `Other`.

    Returns:
        The rendered call, spaces and return annotation stripped.
    """
    sys.path.insert(0, str(package.parent))
    try:
        imported = importlib.import_module(f"{package.name}.{module}")
        return f"Other{inspect.signature(imported.Other)}".replace(
            " -> None", ""
        ).replace(" ", "")
    finally:
        sys.path.remove(str(package.parent))
        for loaded in [key for key in sys.modules if key.startswith(package.name)]:
            del sys.modules[loaded]


@pytest.mark.unit
@pytest.mark.parametrize(
    "module",
    ["ac1", "ac2", "ac2_internal", "ac2_missing", "ac3", "ac3_private"],
)
def test_the_binding_that_ran_is_the_one_that_answers(
    package: Path, module: str
) -> None:
    """Each case against the live object, which is the reporter's method.

    Args:
        package: The fixture package.
        module: The module to resolve in.
    """
    answered = _scan_source(package).resolve(f"{module}.Other").signature

    assert answered.replace(" ", "") == _live(package, module)


@pytest.mark.unit
class TestEachFixHasAnOppositeCase:
    """A fix that only moves the error is not a fix."""

    def test_an_external_import_does_not_swallow_a_broken_internal_one(
        self, package: Path
    ) -> None:
        """AC2's fix nearly broke AA1's control.

        `from .does_not_exist import Base` has this package as its
        top-level name, so the environment satisfies it trivially.
        Treating that as an external import made the `except` branch
        lose a case it should win.
        """
        answered = _scan_source(package).resolve("ac2_internal.Other").signature

        assert answered == "Other(client, *, timeout = 1)"

    def test_a_star_without_dunder_all_still_binds_public_names(
        self, package: Path
    ) -> None:
        """Reading `__all__` must not stop the underscore rule.

        `alt_private` declares no `__all__` and its only class is
        `_Base`, which a star never binds, so the explicit import
        stands.
        """
        answered = _scan_source(package).resolve("ac3_private.Other").signature

        assert answered == "Other(client, *, timeout = 1)"
