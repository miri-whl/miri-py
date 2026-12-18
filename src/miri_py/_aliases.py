"""Old module paths that keep working for one release after the layout move.

Each feature moved into `miri_py.features.<name>` (layout audit step L7).
A caller or a test that imports or patches a name in an old module keeps
working: the old name is the new module itself in `sys.modules`, never a
copy of its names, so patching `miri_py.service.doctor.run_diagnostics`
patches the function the doctor command calls. Copied names would patch
nothing, which is how arghos's trial moves broke nine tests.

`ALIASES` is the whole surface. It is removed in 0.14.0 (step L9) with the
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
from types import CodeType, ModuleType
from typing import Final

#: Old dotted name -> new dotted name. A package that became a module
#: lists its old submodules too, so they resolve under it.
ALIASES: Final[dict[str, str]] = {
    "miri_py.cli": "miri_py.app",
    "miri_py.cli.main": "miri_py.app.cli",
    "miri_py.cli.commands": "miri_py.app",
    "miri_py.cli.commands.serve_cmd": "miri_py.app.serve",
    "miri_py.service": "miri_py.core.service",
    "miri_py.service.core": "miri_py.core.service",
    "miri_py.cli.service_bridge": "miri_py.core.service_bridge",
    "miri_py.cli.output": "miri_framework.cli.output",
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
    "miri_py.cli.commands.score_cmd": "miri_py.features.score.cli.score",
    "miri_py.cli.commands.score_render": "miri_py.features.score.cli.render",
    "miri_py.linter.checks": "miri_py.features.score.engine",
    "miri_py.linter.checks.constants": "miri_py.features.score.engine.constants",
    "miri_py.linter.checks.context": "miri_py.features.score.engine.context",
    "miri_py.linter.checks.doc_blocks": "miri_py.features.score.engine.doc_blocks",
    "miri_py.linter.checks.findings": "miri_py.features.score.engine.findings",
    "miri_py.linter.checks.implementations": "miri_py.features.score.engine.implementations",
    "miri_py.linter.checks.implementations._example_deps": "miri_py.features.score.engine.implementations._example_deps",
    "miri_py.linter.checks.implementations._imports": "miri_py.features.score.engine.implementations._imports",
    "miri_py.linter.checks.implementations._index_documents": "miri_py.features.score.engine.implementations._index_documents",
    "miri_py.linter.checks.implementations._ladder": "miri_py.features.score.engine.implementations._ladder",
    "miri_py.linter.checks.implementations._shared": "miri_py.features.score.engine.implementations._shared",
    "miri_py.linter.checks.implementations._surface_gap": "miri_py.features.score.engine.implementations._surface_gap",
    "miri_py.linter.checks.implementations.agent_metadata": "miri_py.features.score.engine.implementations.agent_metadata",
    "miri_py.linter.checks.implementations.deprecation": "miri_py.features.score.engine.implementations.deprecation",
    "miri_py.linter.checks.implementations.discovery": "miri_py.features.score.engine.implementations.discovery",
    "miri_py.linter.checks.implementations.examples": "miri_py.features.score.engine.implementations.examples",
    "miri_py.linter.checks.implementations.execution": "miri_py.features.score.engine.implementations.execution",
    "miri_py.linter.checks.implementations.freshness": "miri_py.features.score.engine.implementations.freshness",
    "miri_py.linter.checks.implementations.history": "miri_py.features.score.engine.implementations.history",
    "miri_py.linter.checks.implementations.identity": "miri_py.features.score.engine.implementations.identity",
    "miri_py.linter.checks.implementations.network": "miri_py.features.score.engine.implementations.network",
    "miri_py.linter.checks.implementations.packaging": "miri_py.features.score.engine.implementations.packaging",
    "miri_py.linter.checks.implementations.tiered": "miri_py.features.score.engine.implementations.tiered",
    "miri_py.linter.checks.lint_report": "miri_py.features.score.engine.lint_report",
    "miri_py.linter.checks.models": "miri_py.features.score.engine.models",
    "miri_py.linter.checks.pdf_report": "miri_py.features.score.engine.pdf_report",
    "miri_py.linter.checks.policy": "miri_py.features.score.engine.policy",
    "miri_py.linter.checks.presentation": "miri_py.features.score.engine.presentation",
    "miri_py.linter.checks.probes": "miri_py.features.score.engine.probes",
    "miri_py.linter.checks.probes.discovery_apis": "miri_py.features.score.engine.probes.discovery_apis",
    "miri_py.linter.checks.probes.runtime_warnings": "miri_py.features.score.engine.probes.runtime_warnings",
    "miri_py.linter.checks.receipt": "miri_py.features.score.engine.receipt",
    "miri_py.linter.checks.registry": "miri_py.features.score.engine.registry",
    "miri_py.linter.checks.report": "miri_py.features.score.engine.report",
    "miri_py.linter.checks.runner": "miri_py.features.score.engine.runner",
    "miri_py.linter.checks.scoring": "miri_py.features.score.engine.scoring",
    "miri_py.linter.checks.sections": "miri_py.features.score.engine.sections",
    "miri_py.linter.checks.subprocess_runner": "miri_py.features.score.engine.subprocess_runner",
    "miri_py.linter.checks.substance": "miri_py.features.score.engine.substance",
    "miri_py.linter.checks.substance_layout": "miri_py.features.score.engine.substance_layout",
    "miri_py.linter.checks.substance_lenses": "miri_py.features.score.engine.substance_lenses",
    "miri_py.linter.checks.substance_rows": "miri_py.features.score.engine.substance_rows",
    "miri_py.linter.checks.substance_scan": "miri_py.features.score.engine.substance_scan",
    "miri_py.linter.checks.surface": "miri_py.features.score.engine.surface",
    "miri_py.service.execution": "miri_py.features.score.service.execution",
    "miri_py.service.previous_release": "miri_py.features.score.service.previous_release",
    "miri_py.service.score": "miri_py.features.score.service.score",
    "miri_py.service.analysis": "miri_py.features.analyze.service",
    "miri_py.service.analysis.code_quality": "miri_py.features.analyze.service.code_quality",
    "miri_py.service.analysis.report": "miri_py.features.analyze.service.report",
    "miri_py.cli.commands.analyze_cmd": "miri_py.features.analyze.cli",
    "miri_py.linter.integrations": "miri_py.features.analyze.engine.integrations",
    "miri_py.linter.integrations.check_wheel_contents": "miri_py.features.analyze.engine.integrations.check_wheel_contents",
    "miri_py.linter.integrations.protocol": "miri_py.features.analyze.engine.integrations.protocol",
    "miri_py.linter.integrations.pydistcheck": "miri_py.features.analyze.engine.integrations.pydistcheck",
    "miri_py.linter.integrations.pyroma": "miri_py.features.analyze.engine.integrations.pyroma",
    "miri_py.linter.integrations.twine_check": "miri_py.features.analyze.engine.integrations.twine_check",
    "miri_py.linter.constants.integrations": "miri_py.features.analyze.engine.integrations.constants",
    "miri_py.mcp": "miri_py.features.consume.engine",
    "miri_py.mcp.envelope": "miri_py.features.consume.engine.envelope",
    "miri_py.mcp.server": "miri_py.features.consume.engine.server",
    "miri_py.mcp.provider": "miri_py.features.consume.engine.provider",
    "miri_py.mcp.provider.claims": "miri_py.features.consume.engine.provider.claims",
    "miri_py.mcp.provider.constants": "miri_py.features.consume.engine.provider.constants",
    "miri_py.mcp.provider.inventory": "miri_py.features.consume.engine.provider.inventory",
    "miri_py.mcp.provider.operations": "miri_py.features.consume.engine.provider.operations",
    "miri_py.mcp.provider.schema_gate": "miri_py.features.consume.engine.provider.schema_gate",
    "miri_py.mcp.provider.views": "miri_py.features.consume.engine.provider.views",
    "miri_py.service.consume": "miri_py.features.consume.service.consume",
    "miri_py.service.trigger": "miri_py.features.consume.service.trigger",
    "miri_py.cli.commands.consume_cmd": "miri_py.features.consume.cli.consume",
    "miri_py.cli.commands.consume_publisher": "miri_py.features.consume.cli.publisher",
    "miri_py.cli.commands.consume_render": "miri_py.features.consume.cli.render",
    "miri_py.cli.commands.consume_testing": "miri_py.features.consume.cli.testing",
    "miri_py.cli.commands.trigger_cmd": "miri_py.features.consume.cli.trigger",
    "miri_py.cli.commands.mcp_cmd": "miri_py.features.consume.cli.mcp",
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
        """Import the new module, and register the old name's children if it has to.

        A package that became a module has no `__path__`, and Python looks
        a submodule up in `sys.modules` before it asks a parent for one, so
        its children go into `sys.modules` now. A package that is still a
        package is left to the finder, which answers for each child when
        it is imported: registered early, `python -m miri_py.cli.main`
        found the moved module's own spec and `runpy` refused to run it.

        Each child is also set on its parent, as Python does when it loads
        a submodule itself: `import a.b.c as d` and `from a.b import c`
        read the attribute, so a child found only in `sys.modules` failed
        them both (`import miri_py.service.doctor.catalog as c` raised).
        An attribute the parent already has is left alone.

        Args:
            spec: The old name's spec.

        Returns:
            The new module itself, so both names are one object.
        """
        module = importlib.import_module(self._target)
        self._own_spec = module.__spec__
        own = self._own_spec
        if own is not None and own.submodule_search_locations is not None:
            return module
        prefix = f"{spec.name}."
        children = sorted(old for old in ALIASES if old.startswith(prefix))
        for old in children:
            if old not in sys.modules:
                sys.modules[old] = importlib.import_module(ALIASES[old])
        for old in children:
            parent_name, _, attribute = old.rpartition(".")
            parent = (
                module if parent_name == spec.name else sys.modules.get(parent_name)
            )
            if parent is not None and not hasattr(parent, attribute):
                setattr(parent, attribute, sys.modules[old])
        return module

    def get_code(self, fullname: str) -> CodeType | None:
        """The moved module's code, so `python -m <old name>` still runs.

        `runpy` asks the loader for code rather than a module: the
        producer guide told people to run `python -m miri_py.cli.main`.

        Args:
            fullname: The old dotted name (unused: the code is the target's).

        Returns:
            The new module's code object, or None when it has none.
        """
        spec = importlib.util.find_spec(self._target)
        loader = spec.loader if spec is not None else None
        if not isinstance(loader, importlib.abc.InspectLoader):
            return None
        return loader.get_code(self._target)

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
        # The moved file as the origin, so `runpy` gives `-m <old name>`
        # the `__file__` the module reads its own resources from.
        moved_spec = importlib.util.find_spec(moved_to)
        origin = moved_spec.origin if moved_spec is not None else None
        return importlib.util.spec_from_loader(
            fullname, _AliasLoader(moved_to), origin=origin
        )


def install() -> None:
    """Put the finder first on the import path, once."""
    if not any(isinstance(finder, AliasFinder) for finder in sys.meta_path):
        sys.meta_path.insert(0, AliasFinder())


# Installed on import, so `import miri_py` is all it takes.
install()
