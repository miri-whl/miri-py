"""The module paths the layout move retired still import, as the same modules.

The layout standard keeps an old path working for one release by aliasing
it in `sys.modules`, never by copying its names: a patch through the old
name has to reach the code that runs. These tests hold `ALIASES` to that,
and to naming only paths that really moved.
"""

from __future__ import annotations

import importlib
from pathlib import Path

import pytest

from miri_py._aliases import ALIASES, AliasFinder

SOURCE_ROOT = Path(__file__).resolve().parents[2] / "src"


def _file_of(dotted: str) -> list[Path]:
    """Where a dotted name would live as a file or a package.

    Args:
        dotted: A dotted module name.

    Returns:
        The module file and the package `__init__` it could be.
    """
    base = SOURCE_ROOT / dotted.replace(".", "/")
    return [base.with_suffix(".py"), base / "__init__.py"]


@pytest.mark.unit
class TestTheAliases:
    """Each old name is the new module, and nothing else answers for it."""

    @pytest.mark.parametrize(("old", "new"), sorted(ALIASES.items()))
    def test_the_old_name_is_the_new_module(self, old: str, new: str) -> None:
        """One object under two names, so a patch through either reaches it.

        Args:
            old: The retired dotted name.
            new: Where it moved.
        """
        assert importlib.import_module(old) is importlib.import_module(new)

    @pytest.mark.parametrize("old", sorted(ALIASES))
    def test_no_file_is_left_at_the_old_path(self, old: str) -> None:
        """A file left behind would shadow the alias, or be shadowed by it.

        Args:
            old: The retired dotted name.
        """
        assert not any(path.exists() for path in _file_of(old))

    @pytest.mark.parametrize("new", sorted(set(ALIASES.values())))
    def test_each_target_is_a_real_module(self, new: str) -> None:
        """An alias to nothing fails at import, not at the alias table.

        Args:
            new: A dotted name an alias points at.
        """
        assert any(path.exists() for path in _file_of(new))

    def test_a_patch_through_the_old_name_reaches_the_new(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """The reason for aliasing rather than copying names."""
        old = importlib.import_module("miri_py.service.doctor")
        new = importlib.import_module("miri_py.features.doctor.service")

        monkeypatch.setattr(old, "PROGRESS_DONE", "patched")

        assert new.PROGRESS_DONE == "patched"

    @pytest.mark.parametrize(("old", "new"), sorted(ALIASES.items()))
    def test_the_moved_module_keeps_its_own_spec(self, old: str, new: str) -> None:
        """Loading the old name must not rename the module it points at.

        Python sets `__spec__` on a loaded module unconditionally; left
        alone, importing an old name made the moved module's relative
        imports warn that `__package__` disagreed with its spec.

        Args:
            old: The retired dotted name.
            new: Where it moved.
        """
        module = importlib.import_module(old)

        assert module.__spec__ is not None
        assert module.__spec__.name == new

    def test_a_name_not_in_the_table_is_left_to_the_other_finders(self) -> None:
        """The finder answers for the retired paths and nothing more."""
        assert AliasFinder().find_spec("miri_py.service.score", None) is None
