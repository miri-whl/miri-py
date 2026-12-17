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
    "miri_py.service.init": "miri_py.features.init.service",
    "miri_py.cli.commands.init_cmd": "miri_py.features.init.cli",
    "miri_py.core.templates": "miri_py.features.init.engine",
    "miri_py.core.validator": "miri_py.features.validate.engine.validator",
    "miri_py.core.schema_loader": "miri_py.features.validate.engine.schema_loader",
    "miri_py.core.validation_reporting": "miri_py.features.validate.engine.reporting",
    "miri_py.service.validate": "miri_py.features.validate.service.validate",
    "miri_py.service.check": "miri_py.features.validate.service.check",
    "miri_py.cli.validate": "miri_py.features.validate.cli.run",
    "miri_py.cli.commands.validate_cmd": "miri_py.features.validate.cli.validate",
    "miri_py.cli.commands.check_cmd": "miri_py.features.validate.cli.check",
    "miri_py.builders": "miri_py.features.generate.engine.builders",
    "miri_py.builders.api_graph_builder": "miri_py.features.generate.engine.builders.api_graph_builder",
    "miri_py.builders.lifecycle_builder": "miri_py.features.generate.engine.builders.lifecycle_builder",
    "miri_py.builders.manifest_builder": "miri_py.features.generate.engine.builders.manifest_builder",
    "miri_py.builders.migration_builder": "miri_py.features.generate.engine.builders.migration_builder",
    "miri_py.builders.patterns_builder": "miri_py.features.generate.engine.builders.patterns_builder",
    "miri_py.cli.commands.generate_cmd": "miri_py.features.generate.cli",
    "miri_py.core.analyzer": "miri_py.features.generate.engine.analyzer",
    "miri_py.core.api_index": "miri_py.features.generate.engine.api_index",
    "miri_py.core.generation": "miri_py.features.generate.engine.generation",
    "miri_py.core.generation.atomic": "miri_py.features.generate.engine.generation.atomic",
    "miri_py.core.generation.documents": "miri_py.features.generate.engine.generation.documents",
    "miri_py.core.generation.entries": "miri_py.features.generate.engine.generation.entries",
    "miri_py.core.generation.index_assembly": "miri_py.features.generate.engine.generation.index_assembly",
    "miri_py.core.generation.package_facts": "miri_py.features.generate.engine.generation.package_facts",
    "miri_py.core.generation.source_selection": "miri_py.features.generate.engine.generation.source_selection",
    "miri_py.core.generation.summaries": "miri_py.features.generate.engine.generation.summaries",
    "miri_py.core.generation.templates": "miri_py.features.generate.engine.generation.templates",
    "miri_py.core.generator": "miri_py.features.generate.engine.generator",
    "miri_py.core.types": "miri_py.features.generate.engine.types",
    "miri_py.parsers": "miri_py.features.generate.engine.parsers",
    "miri_py.parsers.analysis": "miri_py.features.generate.engine.parsers.analysis",
    "miri_py.parsers.analysis.complexity": "miri_py.features.generate.engine.parsers.analysis.complexity",
    "miri_py.parsers.analysis.definitions": "miri_py.features.generate.engine.parsers.analysis.definitions",
    "miri_py.parsers.analysis.imports": "miri_py.features.generate.engine.parsers.analysis.imports",
    "miri_py.parsers.analysis.nodes": "miri_py.features.generate.engine.parsers.analysis.nodes",
    "miri_py.parsers.analysis.results": "miri_py.features.generate.engine.parsers.analysis.results",
    "miri_py.parsers.ast_parser": "miri_py.features.generate.engine.parsers.ast_parser",
    "miri_py.parsers.docstring_models": "miri_py.features.generate.engine.parsers.docstring_models",
    "miri_py.parsers.docstring_parser": "miri_py.features.generate.engine.parsers.docstring_parser",
    "miri_py.parsers.docstring_styles": "miri_py.features.generate.engine.parsers.docstring_styles",
    "miri_py.parsers.example_annotations": "miri_py.features.generate.engine.parsers.example_annotations",
    "miri_py.parsers.example_extractor": "miri_py.features.generate.engine.parsers.example_extractor",
    "miri_py.parsers.example_patterns": "miri_py.features.generate.engine.parsers.example_patterns",
    "miri_py.parsers.example_scanning": "miri_py.features.generate.engine.parsers.example_scanning",
    "miri_py.service.generate": "miri_py.features.generate.service",
    "miri_py.service.build_job": "miri_py.features.build.service",
    "miri_py.service.build_job.models": "miri_py.features.build.service.models",
    "miri_py.service.build_job.steps": "miri_py.features.build.service.steps",
    "miri_py.core.wheel_enhancer": "miri_py.features.build.engine",
    "miri_py.cli.build": "miri_py.features.build.cli.build",
    "miri_py.cli.build_reporting": "miri_py.features.build.cli.reporting",
}


class _AliasLoader(importlib.abc.Loader):
    """Loads an old name as the module it moved to."""

    def __init__(self, target: str) -> None:
        """Remember where the old name now lives.

        Args:
            target: The new dotted name.
        """
        self._target = target
        self._own_spec: importlib.machinery.ModuleSpec | None = None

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
        self._own_spec = module.__spec__
        prefix = f"{spec.name}."
        for old, new in ALIASES.items():
            if old.startswith(prefix) and old not in sys.modules:
                sys.modules[old] = importlib.import_module(new)
        return module

    def exec_module(self, module: ModuleType) -> None:
        """Give the module back its own spec; nothing else to run.

        Python sets `__spec__` on whatever `create_module` returns, even a
        module that already has one, so loading the old name would leave
        the moved module claiming the old name as its spec. Its relative
        imports would then see `__package__` disagree with the spec's
        parent, which Python warns about now and will refuse later.

        Args:
            module: The new module.
        """
        if self._own_spec is not None:
            module.__spec__ = self._own_spec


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
