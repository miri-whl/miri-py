"""The base-resolution cases we have been given, and what that misses.

The first line of this file used to read "every base-resolution case
any consumer round has ever validated". That was false, and it was
false in the file built to stop false claims.

What it holds is every case that appeared in a reporter's FAILING
table. Their own suite has 107. Three regressions we shipped in
0.10.6 were all among the 70 that are not here, and two of those
three had appeared in their reports as PASSING: AC2 in a "what's
fixed" table, and AC3 as a case that "would be right either way".
That is the same gap one level in. We stopped copying the broken
cases and started copying the broken-and-fixed ones, and a report
still only tables what is broken.

Their suggestion, which we have taken: a report is the wrong source.
The test package is the right one, and they will send it with each
round. Until it arrives this file is a best effort, and saying so is
the point of this paragraph.


The defect behind all of this is a process one. Across eight rounds
every test we wrote came from a case the reporter had filed as
BROKEN, and not one came from a case they had filed as WORKING. Their 0.10.4 report listed the rebound alias `X = Base;
X = Alt` as right; we read that as good news and captured nothing, so
rewriting alias chasing for AA4 was free to break it. It did, and they
found it for us a round later, along with two more of the same kind.

The regression suite existed. It lived on their side.

So the corpus below holds BOTH kinds of case: the ones that work, so a
later fix cannot quietly undo them, and the ones that do not, marked
with the issue that owns them. Each `xfail` is `strict`, so a case that
starts passing FAILS this suite until its marker is removed. A corpus
that silently absorbs good news is how this gap opened in the first
place.

Every case is checked against `inspect.signature` on the real imported
class rather than against a string we chose, which is the reporter's
method and the only one that cannot drift from Python.
"""

from __future__ import annotations

import importlib
import inspect
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Final

import pytest

from miri_framework.mcp.source import _SCANS, _scan_source

from .conftest_corpus import SUPPORT


@dataclass(frozen=True)
class Case:
    """One module whose `Other` class extends something.

    Attributes:
        name: The module's name, which is also the test id.
        source: The module body.
        issue: The open issue owning it, or "" when it should pass.
            A case with an issue is expected to fail, strictly.
        refuses: The answer is deliberately no answer, so there is
            nothing to compare against `inspect`.
    """

    name: str
    source: str
    issue: str = ""
    refuses: bool = False


CASES: Final[tuple[Case, ...]] = (
    # --- Z1: a base keeps the module it came from -------------------
    Case("z1_from_dot", "from . import base\n\n\nclass Other(base.Base):\n    pass\n"),
    Case(
        "z1_from_dot_as",
        "from . import base as b\n\n\nclass Other(b.Base):\n    pass\n",
    ),
    Case(
        "z1_import_dotted",
        "import fx.base\n\n\nclass Other(fx.base.Base):\n    pass\n",
    ),
    Case(
        "z1_import_dotted_as",
        "import fx.base as base\n\n\nclass Other(base.Base):\n    pass\n",
    ),
    Case(
        "z1_from_module_as",
        "from .base import Base as B\n\n\nclass Other(B):\n    pass\n",
    ),
    # --- Z2: whichever binding the source wrote last ----------------
    Case(
        "z2_rebind",
        "from .base import Base\n\n\n"
        "class Base(Base):\n    def __init__(self, local_only):\n"
        "        self.local_only = local_only\n\n\n"
        "class Other(Base):\n    pass\n",
    ),
    Case(
        "z2_reverse",
        "class Base:\n    def __init__(self, local_only):\n"
        "        self.local_only = local_only\n\n\n"
        "from .base import Base  # noqa: E402\n\n\n"
        "class Other(Base):\n    pass\n",
    ),
    # --- Z3 / AA4: aliases ------------------------------------------
    Case(
        "z3_alias",
        "from .base import Base\n\nAlias = Base\n\n\nclass Other(Alias):\n    pass\n",
    ),
    Case(
        "aa4_chain",
        "from .base import Base\n\nA = Base\nB = A\n\n\nclass Other(B):\n    pass\n",
    ),
    # Confirmed right on 0.10.4 and broken by the AA4 fix (AB1).
    Case(
        "ab1_rebound_alias",
        "from .alt import Base as Alt\nfrom .base import Base\n\n"
        "X = Base\nX = Alt\n\n\nclass Other(X):\n    pass\n",
    ),
    Case(
        "ab1_as_target",
        "from .alt import Base as Alt\nfrom .base import Base\n\n"
        "X = Alt\n\n\nclass Other(X):\n    pass\n",
    ),
    Case(
        "ab1_as_target_chain",
        "from .alt import Base as Alt\nfrom .base import Base\n\n"
        "A = Alt\nX = A\n\n\nclass Other(X):\n    pass\n",
    ),
    Case(
        "ab1_as_target_alone",
        "from .alt import Base as Alt\n\nX = Alt\n\n\nclass Other(X):\n    pass\n",
    ),
    Case(
        "ab6_assignment_beats_import",
        "from .alt import Base as X\nfrom .base import Base\n\n"
        "X = Base\n\n\nclass Other(X):\n    pass\n",
    ),
    Case(
        "ab6_attribute_alias",
        "from . import alt\n\nX = alt.Base\n\n\nclass Other(X):\n    pass\n",
    ),
    # --- AA1: only a binding that runs counts -----------------------
    Case(
        "aa1_try_except",
        "try:\n    from .base import Base\nexcept ImportError:\n"
        "    from .alt import Base\n\n\nclass Other(Base):\n    pass\n",
    ),
    Case(
        "aa1_try_missing_module",
        "try:\n    from .nope import Base\nexcept ImportError:\n"
        "    from .base import Base\n\n\nclass Other(Base):\n    pass\n",
    ),
    Case(
        "aa1_version_gate",
        "import sys\n\nif sys.version_info >= (3, 0):\n"
        "    from .base import Base\nelse:\n    from .alt import Base\n\n\n"
        "class Other(Base):\n    pass\n",
    ),
    Case(
        "aa1_version_from_import",
        "from sys import version_info\n\nif version_info >= (3, 0):\n"
        "    from .base import Base\nelse:\n    from .alt import Base\n\n\n"
        "class Other(Base):\n    pass\n",
    ),
    Case(
        "aa1_type_checking",
        "from typing import TYPE_CHECKING\n\nif TYPE_CHECKING:\n"
        "    from .alt import Base\nelse:\n    from .base import Base\n\n\n"
        "class Other(Base):\n    pass\n",
    ),
    Case(
        "aa1_type_checking_dotted",
        "import typing\n\nif typing.TYPE_CHECKING:\n"
        "    from .alt import Base\nelse:\n    from .base import Base\n\n\n"
        "class Other(Base):\n    pass\n",
    ),
    Case(
        "aa1_function_local",
        "from .base import Base\n\n\ndef helper():\n"
        "    from .alt import Base\n\n    return Base\n\n\n"
        "class Other(Base):\n    pass\n",
    ),
    Case(
        "aa1_one_branch_if",
        "import sys\n\nfrom .alt import Base\n\n"
        "if sys.version_info >= (3, 0):\n    from .base import Base\n\n\n"
        "class Other(Base):\n    pass\n",
    ),
    Case(
        "aa1_unsettleable",
        "import sys\n\nif sys.platform == 'win32':\n"
        "    from .base import Base\nelse:\n    from .alt import Base\n\n\n"
        "class Other(Base):\n    pass\n",
        refuses=True,
    ),
    # Right on 0.10.4, broken by the AA1 fix (AB2, AB5).
    Case(
        "ab2_try_else",
        "try:\n    import json\nexcept ImportError:\n"
        "    from .alt import Base\nelse:\n    from .base import Base\n\n\n"
        "class Other(Base):\n    pass\n",
    ),
    Case(
        "ab2_with_block",
        "import contextlib\n\nfrom .alt import Base\n\n"
        "with contextlib.suppress(ImportError):\n    from .base import Base\n\n\n"
        "class Other(Base):\n    pass\n",
    ),
    Case(
        "ab5_try_module_lacks_name",
        "try:\n    from .base import Missing as Base\nexcept ImportError:\n"
        "    from .alt import Base\n\n\nclass Other(Base):\n    pass\n",
    ),
    # --- AA2: followed out of the module that passed it along -------
    Case("aa2_star", "from .base import *\n\n\nclass Other(Base):\n    pass\n"),
    Case(
        "aa2_two_level_reexport",
        "from .inner import Base\n\n\nclass Other(Base):\n    pass\n",
    ),
    Case(
        "ab3_renamed_reexport",
        "from fx.pkg2 import Thing\n\n\nclass Other(Thing):\n    pass\n",
    ),
    Case(
        "ab6_star_after_explicit",
        "from .base import Base\nfrom .alt import *\n\n\n"
        "class Other(Base):\n    pass\n",
    ),
    # --- AC1 to AC3: what 0.10.6 broke, all three confirmed working
    # in an earlier round and none of them captured here ------------
    Case(
        "ac1_assignment_below_the_class",
        "from .alt import Base as Alt\nfrom .base import Base\n\n"
        "X = Base\n\n\nclass Other(X):\n    pass\n\n\nX = Alt\n",
    ),
    Case(
        "ac2_optional_dependency",
        "try:\n    from pydantic import BaseModel as Base\n"
        "except ImportError:\n    from .alt import Base\n\n\n"
        "class Other(Base):\n    count: int = 0\n",
    ),
    Case(
        "ac3_star_respects_dunder_all",
        "from .base import Base\nfrom .alt_all import *\n\n\n"
        "class Other(Base):\n    pass\n",
    ),
    # --- AA3 / AB4: a dotted base splits two ways -------------------
    Case(
        "aa3_module_then_nested",
        "from . import base\n\n\nclass Other(base.Outer.Inner):\n    pass\n",
    ),
    Case(
        "aa3_module_then_nested_decoy",
        "from . import base\n\n\n"
        "class Inner:\n    def __init__(self, local_only):\n"
        "        self.local_only = local_only\n\n\n"
        "class Other(base.Outer.Inner):\n    pass\n",
    ),
    Case(
        "aa3_module_as_then_nested",
        "from . import base as b\n\n\nclass Other(b.Outer.Inner):\n    pass\n",
    ),
    Case(
        "aa3_class_then_nested",
        "from .base import Outer\n\n\nclass Other(Outer.Inner):\n    pass\n",
    ),
    Case(
        "aa3_three_deep",
        "from .base import Outer\n\n\nclass Other(Outer.Inner.Deep):\n    pass\n",
    ),
    Case(
        "ab4_dotted_module_then_nested",
        "import fx.base\n\n\n"
        "class Inner:\n    def __init__(self, local_only):\n"
        "        self.local_only = local_only\n\n\n"
        "class Other(fx.base.Outer.Inner):\n    pass\n",
    ),
    # --- Found by splitting `_place`: readings no case had reached --
    Case(
        "dotted_base_through_a_reexport",
        "from . import inner\n\n\nclass Other(inner.Base):\n    pass\n",
    ),
    Case(
        "dotted_base_on_a_local_object",
        "import types\n\n\n"
        "class Base:\n    def __init__(self, local_only):\n"
        "        self.local_only = local_only\n\n\n"
        "space = types.SimpleNamespace(Base=Base)\n\n\n"
        "class Other(space.Base):\n    pass\n",
    ),
    Case(
        "import_that_never_ran_after_a_local_class",
        "import contextlib\n\n\n"
        "class Base:\n    def __init__(self, local_only):\n"
        "        self.local_only = local_only\n\n\n"
        "with contextlib.suppress(ImportError):\n    from .nope import Base\n\n\n"
        "class Other(Base):\n    pass\n",
    ),
    Case(
        "reexport_by_assignment",
        "from .assigned import Base\n\n\nclass Other(Base):\n    pass\n",
        refuses=True,
    ),
    Case(
        "late_star_after_explicit",
        "from .thing import *\nfrom .base import Base\nfrom .alt import *\n\n\n"
        "class Other(Base):\n    pass\n",
        issue="a star import is dated by the file's first star, not its last",
    ),
)


@pytest.fixture(scope="module")
def corpus(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """One package holding every case, written once.

    Module scope because the scan is the expensive part and no case
    mutates the tree.

    Args:
        tmp_path_factory: For a session directory.

    Returns:
        The package directory.
    """
    root = tmp_path_factory.mktemp("corpus") / "fx"
    root.mkdir()
    for name, body in SUPPORT.items():
        target = root / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(body, encoding="utf-8")
    for case in CASES:
        (root / f"{case.name}.py").write_text(case.source, encoding="utf-8")
    return root


def _live(corpus: Path, module: str) -> str:
    """What `inspect` says `Other` takes, with spaces stripped.

    Args:
        corpus: The package directory.
        module: The case module's name.

    Returns:
        The rendered call.
    """
    sys.path.insert(0, str(corpus.parent))
    try:
        imported = importlib.import_module(f"{corpus.name}.{module}")
        # `-> None` is what `inspect` reports for a generated
        # `__init__`, on a dataclass or a Pydantic model. It is a
        # return annotation, not a parameter, and no caller writes it.
        return f"Other{inspect.signature(imported.Other)}".replace(
            " -> None", ""
        ).replace(" ", "")
    finally:
        sys.path.remove(str(corpus.parent))
        for loaded in [key for key in sys.modules if key.startswith(corpus.name)]:
            del sys.modules[loaded]


@pytest.mark.unit
@pytest.mark.parametrize(
    "case",
    [
        pytest.param(
            case,
            id=case.name,
            marks=pytest.mark.xfail(reason=f"open: {case.issue}", strict=True)
            if case.issue
            else (),
        )
        for case in CASES
    ],
)
def test_the_base_resolves_the_way_python_resolves_it(
    corpus: Path, case: Case, monkeypatch: pytest.MonkeyPatch
) -> None:
    """One case, against the live object rather than a chosen string.

    `strict` on the xfails is the point of the file: a case that
    starts passing fails here until its marker goes, so good news
    cannot be absorbed silently. That absorption is what let the AA4
    fix break a case the reporter had already confirmed.

    Args:
        corpus: The package holding every case.
        case: The case to resolve.
        monkeypatch: For the cache environment variable.
    """
    monkeypatch.setenv("MIRI_NO_SCAN_CACHE", "1")
    _SCANS.clear()

    answered = _scan_source(corpus).resolve(f"{case.name}.Other").signature

    if case.refuses:
        assert answered == "", f"{case.name} must refuse rather than guess"
        return
    assert answered.replace(" ", "") == _live(corpus, case.name)
