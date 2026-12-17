"""Old module paths that keep working for one release after the layout move.

Each feature moved into `miri_py.features.<name>` (layout audit step L7).
A caller or a test that imports or patches a name in an old module keeps
working: the old name is the new module itself in `sys.modules`, never a
copy of its names, so patching `miri_py.service.doctor.run_diagnostics`
patches the function the doctor command calls. Copied names would patch
nothing, which is how arghos's trial moves broke nine tests.

`ALIASES` is the whole surface. It is removed in 0.13.0 (step L9) with the
other deprecated surfaces, and `tests/unit/test_aliases.py` holds every
entry to a real target and an absent old file.
"""

from __future__ import annotations

import importlib
import importlib.abc
import importlib.machinery
import importlib.util
import sys
from collections.abc import Sequence
from types import ModuleType
from typing import Final

#: Old dotted name -> new dotted name. A package that became a module
#: lists its old submodules too, so they resolve under it.
ALIASES: Final[dict[str, str]] = {
    "miri_py.service.doctor": "miri_py.features.doctor.service",
    "miri_py.service.doctor.catalog": "miri_py.features.doctor.engine.catalog",
    "miri_py.service.doctor.probes": "miri_py.features.doctor.engine.probes",
    "miri_py.cli.commands.doctor_cmd": "miri_py.features.doctor.cli",
    "miri_py.service.version": "miri_py.features.meta.service.version",
    "miri_py.service.changelog": "miri_py.features.meta.service.changelog",
    "miri_py.service.update": "miri_py.features.meta.service.update",
    "miri_py.service.conformance": "miri_py.features.meta.service.conformance",
    "miri_py.cli.describe": "miri_py.features.meta.cli.describe",
    "miri_py.cli.commands.version_cmd": "miri_py.features.meta.cli.version",
    "miri_py.cli.commands.changelog_cmd": "miri_py.features.meta.cli.changelog",
    "miri_py.cli.commands.update_cmd": "miri_py.features.meta.cli.update",
    "miri_py.cli.commands.conformance_cmd": "miri_py.features.meta.cli.conformance",
    "miri_py.cli.commands.upgrade_cmd": "miri_py.features.meta.cli.upgrade",
}


class _AliasLoader(importlib.abc.Loader):
    """Loads an old name as the module it moved to."""

    def __init__(self, target: str) -> None:
        """Remember where the old name now lives.

        Args:
            target: The new dotted name.
        """
        self._target = target

    def create_module(self, spec: importlib.machinery.ModuleSpec) -> ModuleType:
        """Import the new module and register the old name's children.

        The children go into `sys.modules` now because a package that
        became a module has no `__path__`, and Python looks a submodule up
        in `sys.modules` before it asks a parent for one.

        Args:
            spec: The old name's spec.

        Returns:
            The new module itself, so both names are one object.
        """
        module = importlib.import_module(self._target)
        prefix = f"{spec.name}."
        for old, new in ALIASES.items():
            if old.startswith(prefix) and old not in sys.modules:
                sys.modules[old] = importlib.import_module(new)
        return module

    def exec_module(self, module: ModuleType) -> None:
        """Nothing to run: the new module ran when it was imported.

        Args:
            module: The new module.
        """


class AliasFinder(importlib.abc.MetaPathFinder):
    """Answers for the old names in `ALIASES`, and for nothing else."""

    def find_spec(
        self,
        fullname: str,
        path: Sequence[str] | None,
        target: ModuleType | None = None,
    ) -> importlib.machinery.ModuleSpec | None:
        """A spec for an old name, or None to let the next finder look.

        Args:
            fullname: The dotted name being imported.
            path: The parent package's search path (unused).
            target: The module being reloaded, if any (unused).

        Returns:
            The spec that loads the new module, or None.
        """
        moved_to = ALIASES.get(fullname)
        if moved_to is None:
            return None
        return importlib.util.spec_from_loader(fullname, _AliasLoader(moved_to))


def install() -> None:
    """Put the finder first on the import path, once."""
    if not any(isinstance(finder, AliasFinder) for finder in sys.meta_path):
        sys.meta_path.insert(0, AliasFinder())


# Installed on import, so `import miri_py` is all it takes.
install()
