"""What the `.data` scheme does to reachability, pinned on purpose.

The checklist's *Reachability* clause says two things that disagree for
two of the five PEP 427 `.data` keys. It gives an operational test —
a path counts when `importlib.resources.files(<import package>)` can
open it — and then a blanket gloss: a member "routed through the PEP 427
`.data` scheme" does not satisfy a check requiring that path.

`.data/purelib/` and `.data/platlib/` install *into* site-packages.
`pkg-1.0.data/purelib/mypkg/x.py` lands at `mypkg/x.py`, where the
operational test resolves it and the gloss still rejects it. The other
three keys — `scripts`, `headers`, `data` — install outside every import
package, so both readings agree.

`within_import_package` implements the gloss. These tests pin that,
because the alternative is a reference implementation scoring a wheel
differently from the clause it publishes, and the conformance contract
is the thing that would break.

They are written to FAIL if someone changes the predicate without the
committee answering `standards-contribution/reachability-data-scheme.md`
— the failure message says so. This is a pin, not an endorsement: the
excluded-purelib case is a known false negative, latent only because no
corpus wheel is built `Root-Is-Purelib: false` with a relocated package.
"""

from __future__ import annotations

from pathlib import Path
from typing import Final

import pytest

from miri_py.features.score.engine.context import WheelContext
from tests.unit.linter.checks.test_implementations import build_wheel

#: The five keys PEP 427 defines under `<name>-<version>.data/`.
INSTALLS_INTO_SITE_PACKAGES: Final[tuple[str, ...]] = ("purelib", "platlib")
INSTALLS_ELSEWHERE: Final[tuple[str, ...]] = ("scripts", "headers", "data")

#: The import package `build_wheel` ships.
PACKAGE: Final[str] = "example_pkg"

#: The `.data` root a wheel of this name/version would carry.
DATA_ROOT: Final[str] = "example_pkg-1.2.0.data"


def _context(tmp_path: Path, extra: str) -> WheelContext:
    """A real wheel carrying one extra member, and a context over it.

    Args:
        tmp_path: The test's directory.
        extra: An archive member path to add.

    Returns:
        The context, reading the wheel it was built from.
    """
    tmp_path.mkdir(parents=True, exist_ok=True)
    wheel = build_wheel(tmp_path, {extra: "print('hi')\n"})
    return WheelContext(wheel)


@pytest.mark.unit
class TestTheGlossIsWhatShips:
    """Every `.data` key is excluded, including the importable two."""

    @pytest.mark.parametrize("key", INSTALLS_INTO_SITE_PACKAGES)
    def test_the_importable_keys_are_still_excluded(
        self, tmp_path: Path, key: str
    ) -> None:
        """The known false negative, pinned.

        `.data/purelib/example_pkg/x.py` installs to `example_pkg/x.py`
        and imports fine, so the clause's operational test would accept
        it. The gloss does not, and the gloss is normative.
        """
        member = f"{DATA_ROOT}/{key}/{PACKAGE}/quickstart.py"
        context = _context(tmp_path / key, member)

        assert not context.within_import_package(member), (
            f"`.data/{key}/` is now treated as reachable. That may well be "
            "correct — it installs into site-packages — but it departs from "
            "the published clause. Do not land it without the committee's "
            "answer to standards-contribution/reachability-data-scheme.md"
        )

    @pytest.mark.parametrize("key", INSTALLS_ELSEWHERE)
    def test_the_keys_that_install_outside_are_excluded(
        self, tmp_path: Path, key: str
    ) -> None:
        """Here both readings of the clause agree, so this is settled."""
        member = f"{DATA_ROOT}/{key}/{PACKAGE}/quickstart.py"
        context = _context(tmp_path / key, member)

        assert not context.within_import_package(member)


@pytest.mark.unit
class TestTheOrdinaryLayoutStillPasses:
    """The control: exclusion must not swallow the normal case."""

    def test_a_member_at_the_archive_root_is_reachable(self, tmp_path: Path) -> None:
        """Without this, a predicate returning False always would pass."""
        member = f"{PACKAGE}/quickstart.py"
        context = _context(tmp_path / "root", member)

        assert context.within_import_package(member)

    def test_the_same_file_differs_only_by_where_it_installs(
        self, tmp_path: Path
    ) -> None:
        """The asymmetry is the finding, so assert it as one.

        One file, two placements, opposite verdicts — which is what
        makes this a statement about reachability rather than about the
        string `quickstart.py`.
        """
        reachable = f"{PACKAGE}/quickstart.py"
        relocated = f"{DATA_ROOT}/purelib/{PACKAGE}/quickstart.py"

        context = _context(tmp_path / "both", relocated)

        assert context.within_import_package(reachable)
        assert not context.within_import_package(relocated)
