"""The package layout: one folder per feature, shared code in core.

miri-py follows the shared layout standard (arghos's
`docs/layout-standard.md`; the audit against it is
`docs/project/layout-audit.md`). Its import rules are held here, read off
each module's imports with `ast`:

1. Core imports no feature and no front end.
2. A feature imports core and its own modules, and another feature only
   along an edge listed in `EDGES`. The edges stay acyclic and short.
3. A feature's CLI imports its service and its records, not its engine.
   (The engine never importing the service or a front end is the
   domain rule in `test_layers.py`.)
4. Nothing imports a front end, except the command that starts the MCP
   server (`test_layers.py` names it).

The package is not in that layout yet: the features still live in
`cli/`, `service/`, `linter/`, `core/` and the rest. So each module is
tagged with the feature it serves in `FEATURE_OF`, and every import that
breaks a rule today is listed by name, with the step of the audit that
removes it. A listed exception that no longer happens fails the test, so
each step deletes its own entries. A new module must be given a feature,
and a new crossing must be listed or avoided.

`miri_framework` is a dependency with its own layout, so imports of it
are not crossings here.
"""

import ast
from collections.abc import Iterator
from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path
from typing import Final

import pytest

from tests.unit.test_layers import (
    PACKAGE,
    SOURCE_ROOT,
    imported_names,
    module_name,
)


class Feature(StrEnum):
    """What a module serves, by the standard's layout."""

    APP = "app"
    CORE = "core"
    SCORE = "score"
    ANALYZE = "analyze"
    GENERATE = "generate"
    INIT = "init"
    BUILD = "build"
    VALIDATE = "validate"
    CONSUME = "consume"
    DOCTOR = "doctor"
    META = "meta"


class Role(StrEnum):
    """Where a module sits inside its feature."""

    CLI = "cli"
    SERVICE = "service"
    ENGINE = "engine"


#: The package's published library API. It re-exports features by
#: design, as `__main__` wires the process, so neither is held to a rule.
UNLAYERED: Final[frozenset[str]] = frozenset({PACKAGE})

#: Shipped examples are documentation a reader runs, not package code.
SKIPPED: Final[tuple[str, ...]] = (f"{PACKAGE}.examples",)

#: Each module's feature, by its longest listed dotted prefix.
FEATURE_OF: Final[dict[str, Feature]] = {
    # The front ends and the process entry: app/ in the target.
    f"{PACKAGE}.__main__": Feature.APP,
    f"{PACKAGE}.cli": Feature.APP,
    f"{PACKAGE}.cli.main": Feature.APP,
    f"{PACKAGE}.cli.commands": Feature.APP,
    f"{PACKAGE}.cli.commands.serve_cmd": Feature.APP,
    f"{PACKAGE}.server": Feature.APP,
    # Shared by every feature: core/ in the target. The CLI kit (the
    # envelope and the progress bridge) is the standard's core/service.
    f"{PACKAGE}._framework": Feature.CORE,
    f"{PACKAGE}._miri": Feature.CORE,
    f"{PACKAGE}._version": Feature.CORE,
    f"{PACKAGE}.constants": Feature.CORE,
    f"{PACKAGE}.service": Feature.CORE,
    f"{PACKAGE}.service.core": Feature.CORE,
    f"{PACKAGE}.cli.output": Feature.CORE,
    f"{PACKAGE}.cli.service_bridge": Feature.CORE,
    f"{PACKAGE}.core": Feature.CORE,
    f"{PACKAGE}.core.models": Feature.CORE,
    f"{PACKAGE}.core.json_types": Feature.CORE,
    f"{PACKAGE}.core.timestamps": Feature.CORE,
    f"{PACKAGE}.core.pyproject": Feature.CORE,
    f"{PACKAGE}.core.package_layout": Feature.CORE,
    f"{PACKAGE}.core.naming": Feature.CORE,
    f"{PACKAGE}.docs": Feature.CORE,
    f"{PACKAGE}.templates": Feature.CORE,
    # score
    f"{PACKAGE}.linter.checks": Feature.SCORE,
    f"{PACKAGE}.linter.wheel_path": Feature.SCORE,
    f"{PACKAGE}.linter.wheel_filename": Feature.SCORE,
    f"{PACKAGE}.service.score": Feature.SCORE,
    f"{PACKAGE}.service.execution": Feature.SCORE,
    f"{PACKAGE}.service.previous_release": Feature.SCORE,
    f"{PACKAGE}.cli.commands.score_cmd": Feature.SCORE,
    f"{PACKAGE}.cli.commands.score_render": Feature.SCORE,
    # analyze: the analyzers, the tool integrations and the old layered
    # linter, wheel discovery included (only the old linter reads it).
    f"{PACKAGE}.linter": Feature.ANALYZE,
    f"{PACKAGE}.service.analysis": Feature.ANALYZE,
    f"{PACKAGE}.cli.commands.analyze_cmd": Feature.ANALYZE,
    # generate
    f"{PACKAGE}.parsers": Feature.GENERATE,
    f"{PACKAGE}.builders": Feature.GENERATE,
    f"{PACKAGE}.core.generator": Feature.GENERATE,
    f"{PACKAGE}.core.generation": Feature.GENERATE,
    f"{PACKAGE}.core.api_index": Feature.GENERATE,
    f"{PACKAGE}.core.analyzer": Feature.GENERATE,
    f"{PACKAGE}.core.types": Feature.GENERATE,
    f"{PACKAGE}.core.example_imports": Feature.GENERATE,
    f"{PACKAGE}.service.generate": Feature.GENERATE,
    f"{PACKAGE}.cli.commands.generate_cmd": Feature.GENERATE,
    # init
    f"{PACKAGE}.core.templates": Feature.INIT,
    f"{PACKAGE}.service.init": Feature.INIT,
    f"{PACKAGE}.cli.commands.init_cmd": Feature.INIT,
    # build
    f"{PACKAGE}.core.wheel_enhancer": Feature.BUILD,
    f"{PACKAGE}.service.build_job": Feature.BUILD,
    f"{PACKAGE}.cli.build": Feature.BUILD,
    f"{PACKAGE}.cli.build_reporting": Feature.BUILD,
    # validate (validate and check)
    f"{PACKAGE}.core.validator": Feature.VALIDATE,
    f"{PACKAGE}.core.validation_models": Feature.VALIDATE,
    f"{PACKAGE}.core.validation_reporting": Feature.VALIDATE,
    f"{PACKAGE}.core.schema_loader": Feature.VALIDATE,
    f"{PACKAGE}.schemas": Feature.VALIDATE,
    f"{PACKAGE}.service.validate": Feature.VALIDATE,
    f"{PACKAGE}.service.check": Feature.VALIDATE,
    f"{PACKAGE}.cli.validate": Feature.VALIDATE,
    f"{PACKAGE}.cli.commands.validate_cmd": Feature.VALIDATE,
    f"{PACKAGE}.cli.commands.check_cmd": Feature.VALIDATE,
    # consume (consume, trigger and the consumer server)
    f"{PACKAGE}.mcp": Feature.CONSUME,
    f"{PACKAGE}.consume": Feature.CONSUME,
    f"{PACKAGE}.integration": Feature.CONSUME,
    f"{PACKAGE}.cli.commands.consume_cmd": Feature.CONSUME,
    f"{PACKAGE}.cli.commands.consume_publisher": Feature.CONSUME,
    f"{PACKAGE}.cli.commands.consume_render": Feature.CONSUME,
    f"{PACKAGE}.cli.commands.consume_testing": Feature.CONSUME,
    f"{PACKAGE}.cli.commands.trigger_cmd": Feature.CONSUME,
    f"{PACKAGE}.cli.commands.mcp_cmd": Feature.CONSUME,
    # doctor
    f"{PACKAGE}.service.doctor": Feature.DOCTOR,
    f"{PACKAGE}.cli.commands.doctor_cmd": Feature.DOCTOR,
    # meta: version, changelog, check-update, describe, deprecations,
    # conformance, and the deprecated upgrade-metadata
    f"{PACKAGE}.core.version_manager": Feature.META,
    f"{PACKAGE}.service.version": Feature.META,
    f"{PACKAGE}.service.changelog": Feature.META,
    f"{PACKAGE}.service.update": Feature.META,
    f"{PACKAGE}.service.deprecations": Feature.META,
    f"{PACKAGE}.service.conformance": Feature.META,
    f"{PACKAGE}.cli.describe": Feature.META,
    f"{PACKAGE}.cli.commands.version_cmd": Feature.META,
    f"{PACKAGE}.cli.commands.changelog_cmd": Feature.META,
    f"{PACKAGE}.cli.commands.update_cmd": Feature.META,
    f"{PACKAGE}.cli.commands.conformance_cmd": Feature.META,
    f"{PACKAGE}.cli.commands.upgrade_cmd": Feature.META,
}

#: Rule 2's dependency map: a feature really using another. Any module
#: of the target feature may be imported today; after L7 only its
#: `__init__.py`.
EDGES: Final[dict[tuple[Feature, Feature], str]] = {
    (Feature.BUILD, Feature.SCORE): "--verify and --attest score through score_wheel",
    (Feature.BUILD, Feature.GENERATE): "a build regenerates the metadata first",
    (Feature.BUILD, Feature.VALIDATE): "--validate-first",
    (Feature.INIT, Feature.GENERATE): "init writes the discovery block generate reads",
    (Feature.META, Feature.SCORE): "conformance runs the check families",
}

#: Imports that break rule 1 or 2 today, by importer and target, with the
#: step that removes each. The importer is one module, or `package.*` for
#: the package and every module under it.
PENDING: Final[dict[tuple[str, str], str]] = {
    # Rule 1: core importing features.
    (
        f"{PACKAGE}.core",
        f"{PACKAGE}.core.analyzer",
    ): "L7: re-exported until generate leaves core/",
    (
        f"{PACKAGE}.core",
        f"{PACKAGE}.core.generator",
    ): "L7: re-exported until generate leaves core/",
    (
        f"{PACKAGE}.core",
        f"{PACKAGE}.core.schema_loader",
    ): "L7: re-exported until validate leaves core/",
    (
        f"{PACKAGE}.core",
        f"{PACKAGE}.core.validator",
    ): "L7: re-exported until validate leaves core/",
    (
        f"{PACKAGE}.core.models",
        f"{PACKAGE}.core.validation_models",
    ): "L5: the validation records shared with core.models move to core",
    # Rule 2: wheel reading, shared by score and the old linter.
    (
        f"{PACKAGE}.linter.*",
        f"{PACKAGE}.linter.wheel_path",
    ): "L5: wheel reading moves to core/wheel.py",
    (
        f"{PACKAGE}.linter.*",
        f"{PACKAGE}.linter.wheel_filename",
    ): "L5: wheel reading moves to core/wheel.py",
    # Rule 2: the old linter's compliance layer reads generate and validate.
    (
        f"{PACKAGE}.linter.validators.miri_compliance",
        f"{PACKAGE}.parsers.ast_parser",
    ): "L1: goes with the old linter, or moves with analyze",
    (
        f"{PACKAGE}.linter.validators.miri_compliance",
        f"{PACKAGE}.core.schema_loader",
    ): "L1: goes with the old linter, or moves with analyze",
    # Rule 2: shared records and helpers borrowed from a feature.
    (
        f"{PACKAGE}.linter.checks.constants",
        f"{PACKAGE}.core.generation.lifecycle",
    ): "L5: the lifecycle records move to core/models.py",
    (
        f"{PACKAGE}.linter.checks.implementations._example_deps",
        f"{PACKAGE}.core.example_imports",
    ): "L5: example imports move to core/source.py",
    (
        f"{PACKAGE}.linter.checks.implementations._imports",
        f"{PACKAGE}.core.example_imports",
    ): "L5: example imports move to core/source.py",
    (
        f"{PACKAGE}.linter.checks.implementations.deprecation",
        f"{PACKAGE}.parsers.deprecation_scanner",
    ): "L5: the deprecation scanner moves to core/source.py",
    (
        f"{PACKAGE}.mcp.provider.operations",
        f"{PACKAGE}.core.generation.lifecycle",
    ): "L5: DocumentIdentity moves to core/models.py",
    (
        f"{PACKAGE}.service.update",
        f"{PACKAGE}.linter.checks.implementations.network",
    ): "L5: http_fetch moves to core/http.py",
    (
        f"{PACKAGE}.service.doctor.probes",
        f"{PACKAGE}.core.version_manager",
    ): "L5: the version manager moves to core/project.py",
    (
        f"{PACKAGE}.cli.commands.doctor_cmd",
        f"{PACKAGE}.service.deprecations",
    ): "L5: the deprecation record moves to core/deprecations.py",
    (
        f"{PACKAGE}.cli.commands.validate_cmd",
        f"{PACKAGE}.service.deprecations",
    ): "L5: the deprecation record moves to core/deprecations.py",
    (
        f"{PACKAGE}.cli.validate",
        f"{PACKAGE}.core.templates",
    ): "0.13.0: the --fix-auto fixers are removed",
}

#: Rule 3 today: CLI modules that import their own feature's engine,
#: nearly all for records that become the feature's models.py in L7.
CLI_REACHES_ENGINE: Final[dict[str, str]] = {
    f"{PACKAGE}.cli.commands.analyze_cmd": "L7: tool names and measurement records",
    f"{PACKAGE}.cli.commands.score_cmd": "L7: the report record and the PDF writer",
    f"{PACKAGE}.cli.commands.score_render": "L7: the report record and its presentation",
    f"{PACKAGE}.cli.commands.consume_cmd": "L6: consume has no service yet",
    f"{PACKAGE}.cli.commands.consume_publisher": "L6: consume has no service yet",
    f"{PACKAGE}.cli.commands.consume_render": "L6: consume has no service yet",
    f"{PACKAGE}.cli.commands.trigger_cmd": "L6: trigger has no service yet",
    f"{PACKAGE}.cli.commands.mcp_cmd": "by design: it starts the consumer server",
    f"{PACKAGE}.cli.describe": "L7: the version record",
    f"{PACKAGE}.cli.validate": "0.13.0: the --fix-auto fixers are removed",
}


@dataclass(frozen=True)
class Crossing:
    """One import from a module of one feature into another's.

    Attributes:
        module: The importing module's dotted name.
        line: The line of the import statement.
        target: The dotted name it imports.
        source: The importing module's feature.
        destination: The imported module's feature.
    """

    module: str
    line: int
    target: str
    source: Feature
    destination: Feature

    def __str__(self) -> str:
        """One readable line for an assertion message.

        Returns:
            The importing module, its line, and the edge it takes.
        """
        return (
            f"{self.module}:{self.line} imports {self.target} "
            f"({self.source} -> {self.destination})"
        )

    def is_allowed(self) -> bool:
        """Whether rules 1 and 2 allow this import.

        Returns:
            True for an import of core, along a listed edge, or listed as
            pending by name.
        """
        if self.destination is Feature.CORE:
            return True
        if (self.source, self.destination) in EDGES:
            return True
        return self.pending_key() is not None

    def pending_key(self) -> tuple[str, str] | None:
        """The PENDING entry that lists this import, if one does.

        Returns:
            The (importer, target) key naming this module, or a package
            above it with `.*`, and this target; None when none does.
        """
        if (self.module, self.target) in PENDING:
            return (self.module, self.target)
        parts = self.module.split(".")
        for end in range(len(parts), 1, -1):
            key = (".".join(parts[:end]) + ".*", self.target)
            if key in PENDING:
                return key
        return None


def feature_of(module: str) -> Feature | None:
    """The feature a dotted module name serves.

    Args:
        module: A dotted module name.

    Returns:
        The feature of its longest listed prefix, or None when no prefix
        is listed (outside the package, or untagged).
    """
    parts = module.split(".")
    for end in range(len(parts), 1, -1):
        found = FEATURE_OF.get(".".join(parts[:end]))
        if found is not None:
            return found
    return None


def role_of(module: str) -> Role:
    """Where a module sits inside its feature, by today's folders.

    Args:
        module: A dotted module name in the package.

    Returns:
        CLI under `cli/`, SERVICE under `service/`, otherwise ENGINE.
    """
    if module.startswith(f"{PACKAGE}.cli."):
        return Role.CLI
    if module.startswith(f"{PACKAGE}.service."):
        return Role.SERVICE
    return Role.ENGINE


def _sources(root: Path) -> Iterator[tuple[str, Path]]:
    """Each module under a package root the rules apply to.

    Args:
        root: The `miri_py` package directory.

    Yields:
        (dotted name, path) for every module but the unlayered and skipped.
    """
    for path in sorted(root.rglob("*.py")):
        module = module_name(path, root)
        if module in UNLAYERED or module.startswith(SKIPPED):
            continue
        yield module, path


def _imports(module: str, path: Path) -> list[tuple[int, str]]:
    """What a source file imports.

    Args:
        module: Its dotted name.
        path: The file.

    Returns:
        (line, dotted name) for each import target.
    """
    tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    return imported_names(module, path.name == "__init__.py", tree)


def untagged(root: Path) -> list[str]:
    """Modules no listed prefix gives a feature.

    Args:
        root: The `miri_py` package directory.

    Returns:
        Their dotted names.
    """
    return [module for module, _ in _sources(root) if feature_of(module) is None]


def crossings(root: Path) -> list[Crossing]:
    """Every import from one feature into another, front ends excluded.

    The front ends import every feature by design. One crossing is kept
    per statement and destination: `from a.b import c` names both `a.b`
    and `a.b.c`.

    Args:
        root: The `miri_py` package directory.

    Returns:
        The crossings, in file order.
    """
    found: list[Crossing] = []
    for module, path in _sources(root):
        source = feature_of(module)
        if source is None or source is Feature.APP:
            continue
        seen: set[tuple[int, Feature]] = set()
        for line, target in _imports(module, path):
            destination = feature_of(target)
            if destination is None or destination is source:
                continue
            if (line, destination) in seen:
                continue
            seen.add((line, destination))
            found.append(Crossing(module, line, target, source, destination))
    return found


def cli_reaching_engine(root: Path) -> dict[str, list[str]]:
    """CLI modules that import their own feature's engine.

    Args:
        root: The `miri_py` package directory.

    Returns:
        Each such CLI module, with the engine modules it imports.
    """
    found: dict[str, list[str]] = {}
    for module, path in _sources(root):
        feature = feature_of(module)
        if feature in (None, Feature.APP, Feature.CORE):
            continue
        if role_of(module) is not Role.CLI:
            continue
        reached = sorted(
            {
                target
                for _, target in _imports(module, path)
                if feature_of(target) is feature and role_of(target) is Role.ENGINE
            }
        )
        if reached:
            found[module] = reached
    return found


def _cycle(edges: set[tuple[Feature, Feature]]) -> list[Feature]:
    """A cycle in a set of directed edges, if there is one.

    Args:
        edges: (from, to) pairs.

    Returns:
        The features of one cycle, in order; empty when acyclic.
    """
    graph: dict[Feature, set[Feature]] = {}
    for start, end in edges:
        graph.setdefault(start, set()).add(end)

    def walk(node: Feature, path: list[Feature]) -> list[Feature]:
        if node in path:
            return path[path.index(node) :]
        for nxt in sorted(graph.get(node, ())):
            cycle = walk(nxt, [*path, node])
            if cycle:
                return cycle
        return []

    for node in sorted(graph):
        cycle = walk(node, [])
        if cycle:
            return cycle
    return []


def _write(root: Path, relative: str, source: str) -> None:
    """Write one module into a scratch package tree.

    Args:
        root: The scratch `miri_py` directory.
        relative: The file's path under it.
        source: The file's text.
    """
    path = root / relative
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(source, encoding="utf-8")


class TestTheSourceTree:
    """The real package keeps the rules, with today's exceptions named."""

    def test_every_module_has_a_feature(self) -> None:
        """A new module is given a home in FEATURE_OF, not left to drift."""
        assert untagged(SOURCE_ROOT) == []

    def test_every_crossing_is_allowed(self) -> None:
        """Rules 1 and 2: core imports no feature; features meet on edges."""
        broken = [c for c in crossings(SOURCE_ROOT) if not c.is_allowed()]

        assert not broken, "\n".join(str(c) for c in broken)

    def test_each_pending_exception_still_happens(self) -> None:
        """A step that removes a crossing deletes its entry too."""
        happening = {c.pending_key() for c in crossings(SOURCE_ROOT)}

        stale = sorted(set(PENDING) - happening)

        assert not stale, f"stale PENDING entries, no longer imported: {stale}"

    def test_each_edge_is_used(self) -> None:
        """The dependency map names only edges the code takes."""
        taken = {(c.source, c.destination) for c in crossings(SOURCE_ROOT)}

        assert set(EDGES) <= taken

    def test_the_edges_are_acyclic(self) -> None:
        """Two features importing each other are one feature, or a defect."""
        assert _cycle(set(EDGES)) == []

    def test_only_the_named_cli_modules_reach_their_engine(self) -> None:
        """Rule 3: a feature's CLI goes through its service."""
        reaching = cli_reaching_engine(SOURCE_ROOT)

        assert set(reaching) == set(CLI_REACHES_ENGINE), (
            f"unlisted: {sorted(set(reaching) - set(CLI_REACHES_ENGINE))}; "
            f"stale: {sorted(set(CLI_REACHES_ENGINE) - set(reaching))}"
        )

    def test_no_feature_imports_a_front_end(self) -> None:
        """Rule 4: the CLI group and the server are assembled, never borrowed."""
        into_app = [c for c in crossings(SOURCE_ROOT) if c.destination is Feature.APP]

        assert not into_app, "\n".join(str(c) for c in into_app)


class TestTheRules:
    """Each rule catches a deliberate bad import in a scratch package."""

    @pytest.mark.parametrize(
        ("relative", "source"),
        [
            ("core/models.py", "from .generator import MetadataGenerator\n"),
            ("constants/x.py", "from ..linter.checks import get_registry\n"),
            ("parsers/x.py", "from ..linter.wheel_path import wheel_path\n"),
            ("linter/checks/x.py", "from ...service.build_job import BuildJob\n"),
            ("service/doctor/x.py", "from ..validate import validate\n"),
            ("builders/x.py", "def f():\n    from miri_py.mcp import server\n"),
            ("service/score.py", "from ..cli.main import cli\n"),
        ],
    )
    def test_a_forbidden_crossing_is_caught(
        self, tmp_path: Path, relative: str, source: str
    ) -> None:
        """An import against rules 1, 2 or 4 is one disallowed crossing.

        Args:
            tmp_path: Where the scratch package is written.
            relative: The importing file's path in the package.
            source: Its text, holding one forbidden import.
        """
        root = tmp_path / PACKAGE
        _write(root, relative, source)

        broken = [c for c in crossings(root) if not c.is_allowed()]

        assert len(broken) == 1

    @pytest.mark.parametrize(
        ("relative", "source"),
        [
            ("parsers/x.py", "from ..core.models import PackageInfo\n"),
            ("service/build_job/x.py", "from ..score import score_wheel\n"),
            ("cli/main.py", "from .commands.score_cmd import score\n"),
            ("linter/checks/x.py", "from .context import WheelContext\n"),
            ("builders/x.py", "from miri_framework.mcp import aliases\n"),
        ],
    )
    def test_an_allowed_import_passes(
        self, tmp_path: Path, relative: str, source: str
    ) -> None:
        """Core, a listed edge, the front end and the framework raise nothing.

        Args:
            tmp_path: Where the scratch package is written.
            relative: The importing file's path in the package.
            source: Its text, holding only allowed imports.
        """
        root = tmp_path / PACKAGE
        _write(root, relative, source)

        assert [c for c in crossings(root) if not c.is_allowed()] == []

    def test_a_cli_reaching_its_engine_is_seen(self, tmp_path: Path) -> None:
        """Rule 3 sees a command importing its feature's engine directly.

        Args:
            tmp_path: Where the scratch package is written.
        """
        root = tmp_path / PACKAGE
        _write(root, "cli/commands/generate_cmd.py", "from ...parsers import x\n")

        reaching = cli_reaching_engine(root)

        assert f"{PACKAGE}.parsers" in reaching[f"{PACKAGE}.cli.commands.generate_cmd"]

    def test_a_cycle_is_found(self) -> None:
        """Two edges in opposite directions are a cycle."""
        edges = {(Feature.BUILD, Feature.SCORE), (Feature.SCORE, Feature.BUILD)}

        assert set(_cycle(edges)) == {Feature.BUILD, Feature.SCORE}
