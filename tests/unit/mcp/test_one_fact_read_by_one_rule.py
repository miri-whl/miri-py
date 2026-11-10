"""The 0.10.7 round: `__all__`, annotated aliases, and reading by line.

Reported as AD1 to AD7. Six were fixed and each came from the same
place: one fact that two readers answered differently, or one bucket
read by the rule belonging to a different question.

- **AD1 to AD4** are one defect in four shapes. `__all__` was read by
  one of the two star paths and not the other (AD1), read once rather
  than folded over every statement that touches it (AD2, AD4), and
  where it could not be folded the reader fell back to the underscore
  rule, which is the rule Python does NOT use once a module declares
  an `__all__` (AD3).
- **AD1 again, underneath:** two star imports in one module were filed
  under one key and read with `bindings_at`, which keeps the last
  line's bindings because bindings of ONE NAME are rivals. Stars are
  not rivals. The first star was discarded, so a name only it exported
  was looked for in the second.
- **AD6** read `X = Alt` and not `X: type = Alt`, one statement kind
  short of the list `exported_names` already handled.
- **AD7** resolved a base's alias from the LAST assignment in the file
  while placing that same base from the assignment in force at the
  class's line. Two tuples built four lines apart in one function, from
  the same bases, and only one of them knew about the line.

Every case is checked against `inspect.signature` on the real imported
class. That is the reporter's method and the only oracle that cannot
drift from Python.

AD5 is not here. `try: from pydantic import NoSuchModel as Base` fails
because the MODULE resolves and the NAME does not, and settling it
needs either importing pydantic, which §5 forbids this consumer, or
concluding a name is absent from a static read, which
MIRI-CONSUMER-011 forbids. Both branches stay possible, so the base
stays unplaced. `tests/integration/test_the_consumers_own_cases.py`
records it as the one open case.
"""

from __future__ import annotations

import ast
import importlib
import inspect
import sys
from pathlib import Path

import pytest

from miri_framework.mcp.aliases import exported_names
from miri_framework.mcp.source import _SCANS, _scan_source

#: The bases every case chooses between. Each takes an argument named
#: after its own module, so the signature says which one was picked.
BASES: dict[str, str] = {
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
}

MODULES: dict[str, str] = {
    **BASES,
    # AD2: `__all__` grown with `+=`, so the star DOES bind `Base`.
    "augassign.py": """
__all__ = ["Unrelated"]
__all__ += ["Base"]


class Base:
    def __init__(self, augassign_only):
        self.augassign_only = augassign_only


class Unrelated:
    pass
""",
    "ad2.py": """
from .base import Base
from .augassign import *


class Other(Base):
    pass
""",
    # AD2's other spelling: `.extend` and `.append` are the same write.
    "extended.py": """
__all__ = ["Unrelated"]
__all__.extend(["Base"])


class Base:
    def __init__(self, extended_only):
        self.extended_only = extended_only


class Unrelated:
    pass
""",
    "ad2_extend.py": """
from .base import Base
from .extended import *


class Other(Base):
    pass
""",
    # AD3: a value no static read can fold. The module HAS an
    # `__all__`, so the underscore rule is not what Python uses, and
    # the star places nothing.
    "concat.py": """
_PUBLIC = ["Unrelated"]
__all__ = _PUBLIC + []


class Base:
    def __init__(self, concat_only):
        self.concat_only = concat_only


class Unrelated:
    pass
""",
    "ad3.py": """
from .base import Base
from .concat import *


class Other(Base):
    pass
""",
    # AD4: assigned twice. Python keeps the second.
    "reassigned.py": """
__all__ = ["Base"]
__all__ = ["Unrelated"]


class Base:
    def __init__(self, reassigned_only):
        self.reassigned_only = reassigned_only


class Unrelated:
    pass
""",
    "ad4.py": """
from .base import Base
from .reassigned import *


class Other(Base):
    pass
""",
    # AD6: the alias written as an annotated assignment.
    "ad6.py": """
from .alt import Base as Alt

X: type = Alt


class Other(X):
    pass
""",
    # AD7: `M = BaseModel`, the class, then `M = Alt` BELOW it.
    "ad7.py": """
from pydantic import BaseModel

from .alt import Base as Alt

M = BaseModel


class Other(M):
    count: int = 0


M = Alt
""",
    # AD7's control, the other way round. This one passed on 0.10.7
    # and has to keep passing.
    "ad8.py": """
from pydantic import BaseModel

from .alt import Base as Alt

M = Alt


class Other(M):
    pass


M = BaseModel
""",
    # The star rule's control: no `__all__`, so a private name is not
    # bound and the explicit import stands.
    "private.py": """
class _Base:
    def __init__(self, private_only):
        self._private_only = private_only
""",
    "ad9.py": """
from .base import Base as _Base
from .private import *


class Other(_Base):
    pass
""",
}

#: AD1 lives in a sub-package, because the defect is a chain that ends
#: at a star: `from .pkg import Base` reaches an `__init__` that
#: defines nothing and star-imports twice.
AD1_PACKAGE: dict[str, str] = {
    "pkg/__init__.py": """
from .real import *
from .hidden import *
""",
    "pkg/real.py": """
class Base:
    def __init__(self, real_only):
        self.real_only = real_only
""",
    "pkg/hidden.py": """
__all__ = ["Unrelated"]


class Base:
    def __init__(self, hidden_only):
        self.hidden_only = hidden_only


class Unrelated:
    pass
""",
    "ad1.py": """
from .pkg import Base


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
    """A package carrying every reproduction of this round.

    Args:
        tmp_path: Per-test directory.

    Returns:
        The package directory.
    """
    root = tmp_path / "fx"
    root.mkdir()
    for name, body in {**MODULES, **AD1_PACKAGE}.items():
        target = root / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(body, encoding="utf-8")
    return root


def _live(package: Path, module: str) -> str:
    """What `inspect` says, which is what each case is checked against.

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
    [
        "ad1",
        "ad2",
        "ad2_extend",
        "ad3",
        "ad4",
        "ad6",
        "ad7",
        "ad8",
        "ad9",
    ],
)
def test_the_base_python_binds_is_the_one_answered(package: Path, module: str) -> None:
    """Each case against the live object, which is the reporter's method.

    Args:
        package: The fixture package.
        module: The module to resolve in.
    """
    answered = _scan_source(package).resolve(f"{module}.Other").signature or ""

    assert answered.replace(" ", "") == _live(package, module)


def _parsed(source: str) -> ast.Module:
    """One module source as a tree.

    Args:
        source: Python source.

    Returns:
        The parsed module.
    """
    return ast.parse(source)


@pytest.mark.unit
class TestTheExportListIsFolded:
    """`__all__` as Python leaves it, not as its first statement set it."""

    def test_no_declaration_is_not_an_empty_one(self) -> None:
        """A module declaring nothing is the underscore-rule case."""
        read = exported_names(_parsed("x = 1"))

        assert read.names is None
        assert read.readable is True

    def test_an_augmented_assignment_extends(self) -> None:
        """AD2: `+=` adds to what the first assignment listed."""
        read = exported_names(_parsed('__all__ = ["A"]\n__all__ += ["B"]\n'))

        assert read.names == frozenset({"A", "B"})

    def test_a_method_call_extends(self) -> None:
        """`.extend` and `.append` write the same list."""
        extended = exported_names(
            _parsed('__all__ = ["A"]\n__all__.extend(["B"])\n__all__.append("C")\n')
        )

        assert extended.names == frozenset({"A", "B", "C"})

    def test_the_last_assignment_wins(self) -> None:
        """AD4: Python uses the list as it stands at the end."""
        read = exported_names(_parsed('__all__ = ["A"]\n__all__ = ["B"]\n'))

        assert read.names == frozenset({"B"})

    def test_a_value_we_cannot_fold_is_not_the_underscore_rule(self) -> None:
        """AD3: the module HAS an `__all__`, so that rule does not apply.

        The two outcomes were one before this: a module declaring
        nothing and a module declaring something unreadable both
        returned None, and the caller then applied a rule Python was
        not going to use.
        """
        read = exported_names(_parsed("_P = [1]\n__all__ = _P + []\n"))

        assert read.readable is False
        assert read.names is None

    def test_a_non_string_element_is_not_foldable(self) -> None:
        """A list of names is a list of strings; anything else is not."""
        read = exported_names(_parsed("__all__ = [SOME_NAME]\n"))

        assert read.readable is False
