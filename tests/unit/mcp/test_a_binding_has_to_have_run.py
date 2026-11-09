"""The binding written last is not the binding that ran.

Reported as AA1 to AA4 against 0.10.4, after Z1 and Z2 established
that a base resolves to whichever binding of its name came last above
the class statement. That rule was applied to every `Import` node in
the tree, so a name bound inside a function, or in the branch of a
`try` that never executed, outranked the one that did.

The reporter found it by defining `Base` three times in one package.
With a single definition every case here passes through the bare-name
fallback, which is luck rather than placement: the same way
`FromModels` passed on 0.10.2. Each fixture below therefore defines
the name in `base.py`, in `alt.py`, and sometimes locally too, so a
rule that picks the wrong binding gives a visibly wrong answer.

Each case is checked against `inspect.signature` on the imported
class, except the one that must refuse to answer.
"""

from __future__ import annotations

import ast
import inspect
import sys
from pathlib import Path
from typing import Any

import pytest

from miri_framework.mcp import reexports
from miri_framework.mcp.imports import import_aliases
from miri_framework.mcp.source import _SCANS, _scan_source

#: `base.Base` takes `(client, *, timeout=1)`; `alt.Base` takes
#: `(alt_only)`. Which one answers is the whole measurement.
BASE = """
class Base:
    def __init__(self, client, *, timeout=1):
        self.client = client


class Outer:
    class Inner:
        def __init__(self, nested_only):
            self.nested_only = nested_only
"""

ALT = """
class Base:
    def __init__(self, alt_only):
        self.alt_only = alt_only
"""

#: Each module binds `Base` a different way and extends it.
MODULES: dict[str, str] = {
    "try_except": """
try:
    from .base import Base
except ImportError:
    from .alt import Base


class Other(Base):
    pass
""",
    "try_missing": """
try:
    from .does_not_exist import Base
except ImportError:
    from .base import Base


class Other(Base):
    pass
""",
    "version_gate": """
import sys

if sys.version_info >= (3, 0):
    from .base import Base
else:
    from .alt import Base


class Other(Base):
    pass
""",
    "not_type_checking": """
from typing import TYPE_CHECKING

if not TYPE_CHECKING:
    from .base import Base
else:
    from .alt import Base


class Other(Base):
    pass
""",
    "type_checking": """
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from .alt import Base
else:
    from .base import Base


class Other(Base):
    pass
""",
    "function_local": """
from .base import Base


def helper():
    from .alt import Base

    return Base


class Other(Base):
    pass
""",
    "reexport": """
from fx import Base


class Other(Base):
    pass
""",
    "reexport_relative": """
from . import Base


class Other(Base):
    pass
""",
    "star": """
from .base import *


class Other(Base):
    pass
""",
    "alias_chain": """
from .base import Base

A = Base
B = A


class Other(B):
    pass
""",
    "nested_behind_module": """
from . import base


class Inner:
    def __init__(self, local_only):
        self.local_only = local_only


class Other(base.Outer.Inner):
    pass
""",
    "nested_behind_module_clean": """
from . import base


class Other(base.Outer.Inner):
    pass
""",
    "nested_behind_class": """
from .base import Outer


class Inner:
    def __init__(self, local_only):
        self.local_only = local_only


class Other(Outer.Inner):
    pass
""",
}

#: The alias reader's own half of AA1, which stayed broken when the
#: binding reader was fixed. A function-local alias of a name the
#: module also aliases must not win.
ALIAS_SCOPE = """
from pydantic import BaseModel as Model


def helper():
    from enum import StrEnum as Model

    return Model


class Thing(Model):
    name: str
    count: int = 0
"""

#: A conditional nothing can settle. The base IS shadowed and we
#: cannot say by what, so the only honest answer is none.
UNSETTLEABLE = """
import sys

if sys.platform == "win32":
    from .base import Base
else:
    from .alt import Base


class Other(Base):
    pass
"""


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
    """A package defining `Base` three times over.

    Args:
        tmp_path: Per-test directory.

    Returns:
        The package directory.
    """
    root = tmp_path / "fx"
    root.mkdir()
    (root / "__init__.py").write_text("from .base import Base\n", encoding="utf-8")
    (root / "base.py").write_text(BASE, encoding="utf-8")
    (root / "alt.py").write_text(ALT, encoding="utf-8")
    for name, body in MODULES.items():
        (root / f"{name}.py").write_text(body, encoding="utf-8")
    (root / "unsettleable.py").write_text(UNSETTLEABLE, encoding="utf-8")
    (root / "alias_scope.py").write_text(ALIAS_SCOPE, encoding="utf-8")
    return root


def _live(package: Path, module: str) -> str:
    """What `inspect` says `Other` takes in one module.

    Args:
        package: The package directory.
        module: The module inside it.

    Returns:
        The rendered call, spaces stripped.
    """
    sys.path.insert(0, str(package.parent))
    try:
        imported: Any = __import__(f"{package.name}.{module}", fromlist=["Other"])
        rendered = f"Other{inspect.signature(imported.Other)}"
    finally:
        sys.path.remove(str(package.parent))
        for loaded in [key for key in sys.modules if key.startswith(package.name)]:
            del sys.modules[loaded]
    return rendered.replace(" ", "")


@pytest.mark.unit
class TestOnlyABindingThatRunsCounts:
    """AA1: scope, which `ast.walk` threw away."""

    @pytest.mark.parametrize(
        "module",
        [
            "try_except",
            "try_missing",
            "version_gate",
            "not_type_checking",
            "type_checking",
            "function_local",
        ],
    )
    def test_the_running_branch_answers(self, package: Path, module: str) -> None:
        """Six ways to bind one name conditionally.

        `try_missing` is the reporter's control: the `try` body names
        a module the package does not ship, so the handler is what
        ran. Taking the body outright, which was the suggested fix,
        would break it.

        Args:
            package: The fixture package.
            module: The module to resolve in.
        """
        scan = _scan_source(package)

        assert scan.resolve(f"{module}.Other").signature.replace(" ", "") == _live(
            package, module
        )

    def test_an_unsettleable_conditional_refuses_to_answer(self, package: Path) -> None:
        """A missing answer beats a confident wrong one.

        `sys.platform` cannot be read off the source, and both
        branches resolve, so there is no honest pick. Guessing the
        body would hand a reader the Windows base on Linux.
        """
        scan = _scan_source(package)

        assert scan.resolve("unsettleable.Other").signature == ""


@pytest.mark.unit
class TestANameIsFollowedOutOfTheModuleThatPassedItAlong:
    """AA2: re-exports and star imports."""

    @pytest.mark.parametrize("module", ["reexport", "reexport_relative", "star"])
    def test_the_chain_reaches_the_definition(self, package: Path, module: str) -> None:
        """`__init__` defines nothing and re-exports everything.

        Args:
            package: The fixture package.
            module: The module to resolve in.
        """
        scan = _scan_source(package)

        assert scan.resolve(f"{module}.Other").signature.replace(" ", "") == _live(
            package, module
        )


@pytest.mark.unit
class TestADottedBaseSplitsTwoWays:
    """AA3: a module prefix in front of a nested class."""

    @pytest.mark.parametrize(
        "module",
        ["nested_behind_module", "nested_behind_module_clean", "nested_behind_class"],
    )
    def test_the_owner_chain_is_found_either_side_of_the_module(
        self, package: Path, module: str
    ) -> None:
        """`base.Outer.Inner` splits as module + owner + class.

        The head was resolved without the candidate list `Z1` needed,
        so this spelling was never placed and fell through to the
        bare tail.

        Args:
            package: The fixture package.
            module: The module to resolve in.
        """
        scan = _scan_source(package)

        assert scan.resolve(f"{module}.Other").signature.replace(" ", "") == _live(
            package, module
        )


@pytest.mark.unit
class TestAnAliasChainIsFollowed:
    """AA4: `A = Base` then `B = A`."""

    def test_two_links_reach_the_class(self, package: Path) -> None:
        """One link resolved only where the name was unique."""
        scan = _scan_source(package)

        assert scan.resolve("alias_chain.Other").signature.replace(" ", "") == _live(
            package, "alias_chain"
        )


@pytest.mark.unit
class TestTheAliasReaderHasTheSameScope:
    """AA1's other half, in the function the report pointed at.

    `import_aliases` read assignments from the module body and
    imports from a full tree walk. Fixing the binding reader left
    that walk in place, so a function-local alias still decided what
    a module-level name stood for.

    Both directions were wrong and the second was worse. A local
    `StrEnum` alias made a Pydantic model stop being keyword-
    constructed, which costs a signature. A local `BaseModel` alias
    made a `StrEnum` render as `Thing()` when it takes `*values`,
    which is a wrong answer rather than a missing one.
    """

    def test_a_function_local_alias_does_not_win(self, package: Path) -> None:
        """The module-level alias is the one in scope for a base.

        A Pydantic model, so the answer turns on whether `Model`
        resolved to `BaseModel`: keyword-only if it did, nothing at
        all if it resolved to the local `StrEnum` alias.
        """
        scan = _scan_source(package)

        assert scan.resolve("alias_scope.Thing").signature == (
            "Thing(*, name: str, count: int = 0)"
        )

    def test_the_alias_table_resolves_to_the_module_level_name(
        self, package: Path
    ) -> None:
        """Measured on the table itself, so the cause is pinned.

        The signature test above would also pass if the base reader
        stopped using aliases at all.
        """
        tree = ast.parse((package / "alias_scope.py").read_text(encoding="utf-8"))

        assert import_aliases(tree).resolve("Model") == "BaseModel"


@pytest.mark.unit
class TestAPackageMayReExportWithAStar:
    """`__init__` re-exports by star, so there is no name to follow.

    Its own package, because an `__init__` that ALSO names the import
    shortcuts this path entirely. The first version of this test put
    both forms in one `__init__`, passed, and covered nothing:
    instrumenting showed the star fallback answering zero times.

    That fallback is reached from the middle of a re-export chain and
    was answering zero times across every fixture and this project's
    own source, which is how a correct path and a dead one look the
    same from the outside.
    """

    @pytest.fixture
    def starred(self, tmp_path: Path) -> Path:
        """A package whose `__init__` re-exports with a star only.

        `alt.py` exists so the bare-name fallback has a wrong answer
        available. Without it the test would pass through luck.

        Args:
            tmp_path: Per-test directory.

        Returns:
            The package directory.
        """
        root = tmp_path / "fx"
        root.mkdir()
        (root / "__init__.py").write_text("from .base import *\n", encoding="utf-8")
        (root / "base.py").write_text(BASE, encoding="utf-8")
        (root / "alt.py").write_text(ALT, encoding="utf-8")
        (root / "user.py").write_text(
            "from fx import Base\n\n\nclass Other(Base):\n    pass\n",
            encoding="utf-8",
        )
        return root

    def test_the_chain_crosses_the_star(self, starred: Path) -> None:
        """`from fx import Base` reaches `base.py`, not `alt.py`.

        Args:
            starred: The star-re-exporting package.
        """
        scan = _scan_source(starred)

        assert scan.resolve("user.Other").signature == ("Other(client, *, timeout = 1)")

    def test_the_star_fallback_is_what_answers(self, starred: Path) -> None:
        """Pins the cause, not just the result.

        The assertion above would also pass if the bare-name fallback
        happened to pick `base.py`, which is the luck this package's
        three definitions exist to remove.
        """
        reached: list[int] = []
        original = reexports._star_in

        def counted(*args: object, **kwargs: object) -> object:
            reached.append(1)
            return original(*args, **kwargs)  # type: ignore[arg-type]

        reexports._star_in = counted  # type: ignore[assignment]
        try:
            _scan_source(starred)
        finally:
            reexports._star_in = original  # type: ignore[assignment]

        assert reached
