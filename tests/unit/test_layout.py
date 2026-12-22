"""The package layout: one folder per feature, shared code in core.

miri-py follows the shared layout standard (arghos's
`docs/design/layout-standard.md`; the audit against it is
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

Every feature has moved to `features/<name>/` (audit steps L1 to L8).
What has not moved is the old linter, `linter/`, which 0.14.0 deletes,
and the old module paths, which `_aliases.py` keeps until then. So each
module is still tagged with the feature it serves in `FEATURE_OF`, and
every import that breaks a rule today is listed by name in `PENDING` or
`CLI_REACHES_ENGINE`, with the step or release that removes it. A listed
exception that no longer happens fails the test, so each step deletes its
own entries. A new module must be given a feature, and a new crossing
must be listed or avoided.

`miri_framework` is a dependency with its own layout, so imports of it
are not crossings here.
"""

import ast
import shutil
import subprocess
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

#: The checkout holding the package, where git answers for it.
REPOSITORY_ROOT: Final[Path] = SOURCE_ROOT.parents[1]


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


#: The package's published library API, which re-exports features by
#: design, and the `features` namespace, which holds them and imports
#: nothing. Neither is held to a rule.
UNLAYERED: Final[frozenset[str]] = frozenset({PACKAGE, f"{PACKAGE}.features"})

#: Shipped examples are documentation a reader runs, not package code.
SKIPPED: Final[tuple[str, ...]] = (f"{PACKAGE}.examples",)

#: Each module's feature, by its longest listed dotted prefix.
FEATURE_OF: Final[dict[str, Feature]] = {
    # The front ends and the process entry: app/ (the CLI group and the server).
    f"{PACKAGE}.__main__": Feature.APP,
    f"{PACKAGE}.app": Feature.APP,
    # Shared by every feature: core/, which holds the service contract
    # (`core.service`) and the CLI's half of it (`core.service_bridge`);
    # the envelope kit is the framework's.
    f"{PACKAGE}._aliases": Feature.CORE,
    f"{PACKAGE}._framework": Feature.CORE,
    f"{PACKAGE}._miri": Feature.CORE,
    f"{PACKAGE}._version": Feature.CORE,
    f"{PACKAGE}.constants": Feature.CORE,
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
    f"{PACKAGE}.features.score": Feature.SCORE,
    # analyze: the command, its service and the tool integrations, and
    # the old layered linter its deprecated "miri" row runs, wheel
    # discovery included (only the old linter reads it). The old linter
    # stays in linter/ until 0.14.0 deletes it.
    f"{PACKAGE}.features.analyze": Feature.ANALYZE,
    f"{PACKAGE}.linter": Feature.ANALYZE,
    # generate
    f"{PACKAGE}.features.generate": Feature.GENERATE,
    # init
    f"{PACKAGE}.features.init": Feature.INIT,
    # build
    f"{PACKAGE}.features.build": Feature.BUILD,
    # validate (validate and check)
    f"{PACKAGE}.features.validate": Feature.VALIDATE,
    # consume (consume, trigger and the consumer server)
    f"{PACKAGE}.features.consume": Feature.CONSUME,
    # doctor
    f"{PACKAGE}.features.doctor": Feature.DOCTOR,
    # meta: version, changelog, check-update, describe, conformance,
    # and the deprecated upgrade-metadata
    f"{PACKAGE}.features.meta": Feature.META,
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
    # Rule 2: the old linter's compliance layer reads generate and validate.
    (
        f"{PACKAGE}.linter.validators.miri_compliance",
        f"{PACKAGE}.features.generate.engine.parsers.ast_parser",
    ): "L1: goes with the old linter, or moves with analyze",
    (
        f"{PACKAGE}.linter.validators.miri_compliance",
        f"{PACKAGE}.features.validate",
    ): "L1: goes with the old linter, or moves with analyze",
    # Rule 2: removed with a deprecated surface.
    (
        f"{PACKAGE}.features.validate.cli.run",
        f"{PACKAGE}.features.init",
    ): "0.14.0: the --fix-auto fixers are removed",
}

#: Rule 3 today: CLI modules that import their own feature's engine,
#: nearly all for records that become the feature's models.py in L7.
CLI_REACHES_ENGINE: Final[dict[str, str]] = {
    f"{PACKAGE}.features.analyze.cli": (
        "0.14.0: the notes under the deprecated miri row go with the old linter"
    ),
    f"{PACKAGE}.features.score.cli.score": "L7: the report record and the PDF writer",
    f"{PACKAGE}.features.score.cli.render": "L7: the report record and its presentation",
    f"{PACKAGE}.features.consume.cli.mcp": "by design: it starts the consumer server",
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
            return through_public_api(self.target)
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


#: Where a moved feature's modules sit: `features.<name>.<module>`.
FEATURES: Final[str] = f"{PACKAGE}.features"
FEATURE_ROLES: Final[dict[str, Role]] = {
    "cli": Role.CLI,
    "mcp": Role.CLI,
    "service": Role.SERVICE,
}


def role_of(module: str) -> Role:
    """Where a module sits inside its feature.

    Args:
        module: A dotted module name in the package.

    Returns:
        For a moved feature, by its module name (the package itself is
        its public API, with the service); otherwise CLI under `app/`,
        and ENGINE elsewhere.
    """
    if module.startswith(f"{FEATURES}."):
        parts = module.split(".")
        if len(parts) == 3:
            return Role.SERVICE
        return FEATURE_ROLES.get(parts[3], Role.ENGINE)
    if module.startswith(f"{PACKAGE}.app."):
        return Role.CLI
    return Role.ENGINE


def through_public_api(target: str) -> bool:
    """Whether an import of another feature goes through its `__init__.py`.

    Only a moved feature has one; an import of a feature still in the old
    folders passes until it moves.

    Args:
        target: The dotted name imported.

    Returns:
        False when the target is a module inside `features/<name>/`.
    """
    parts = target.split(".")
    return not (target.startswith(f"{FEATURES}.") and len(parts) > 3)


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

    Only a target that is a module counts. `from . import score_wheel`
    names `features.score.score_wheel`, a name the feature's public API
    exports, not a module of its engine; `from .engine import x` still
    names the `engine` module.

    Returns:
        Each such CLI module, with the engine modules it imports.
    """
    found: dict[str, list[str]] = {}
    sources = list(_sources(root))
    modules = {module for module, _ in sources}
    for module, path in sources:
        feature = feature_of(module)
        if feature in (None, Feature.APP, Feature.CORE):
            continue
        if role_of(module) is not Role.CLI:
            continue
        reached = sorted(
            {
                target
                for _, target in _imports(module, path)
                if target in modules
                and feature_of(target) is feature
                and role_of(target) is Role.ENGINE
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

    def test_each_tag_names_a_real_module(self) -> None:
        """A tag left behind by a move is stale, not harmless."""
        modules = {module_name(path, SOURCE_ROOT) for path in SOURCE_ROOT.rglob("*.py")}

        stale = sorted(set(FEATURE_OF) - modules)

        assert not stale, f"FEATURE_OF names modules that do not exist: {stale}"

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
            ("core/models.py", "from ..features.generate import CodeAnalyzer\n"),
            ("constants/x.py", "from ..linter.checks import get_registry\n"),
            (
                "features/generate/engine/x.py",
                "from ....linter.checks import get_registry\n",
            ),
            (
                "features/score/engine/x.py",
                "from ....features.build import BuildJob\n",
            ),
            (
                "features/score/service/score.py",
                "from ....features.validate import quick_check\n",
            ),
            (
                "features/generate/engine/builders/x.py",
                "def f():\n    from miri_py.features.consume.engine import server\n",
            ),
            ("features/score/service/x.py", "from ....app.cli import miri\n"),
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
            (
                "features/generate/engine/x.py",
                "from ....core.models import PackageInfo\n",
            ),
            (
                "features/build/service/x.py",
                "from ....features.score import score_wheel\n",
            ),
            ("app/cli.py", "from ..features.score.cli.score import score\n"),
            ("features/score/engine/x.py", "from .context import WheelContext\n"),
            (
                "features/generate/service.py",
                "from miri_framework.mcp import aliases\n",
            ),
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
        _write(root, "features/generate/engine/__init__.py", "")
        _write(root, "features/generate/cli.py", "from .engine import parsers\n")

        reaching = cli_reaching_engine(root)

        engine = f"{PACKAGE}.features.generate.engine"
        assert engine in reaching[f"{PACKAGE}.features.generate.cli"]

    def test_a_name_from_the_public_api_is_not_the_engine(self, tmp_path: Path) -> None:
        """`from . import score_wheel` goes through the feature's `__init__.py`.

        Args:
            tmp_path: Where the scratch package is written.
        """
        root = tmp_path / PACKAGE
        _write(root, "features/score/__init__.py", "")
        _write(root, "features/score/mcp.py", "from . import score_wheel\n")

        assert cli_reaching_engine(root) == {}

    @pytest.mark.parametrize(
        ("target", "allowed"),
        [
            (f"{PACKAGE}.features.score", True),
            (f"{PACKAGE}.features.score.service", False),
            (f"{PACKAGE}.features.score.engine.context", False),
            (f"{PACKAGE}.linter.checks.context", True),
        ],
    )
    def test_another_feature_is_reached_through_its_init(
        self, target: str, allowed: bool
    ) -> None:
        """Rule 2 for a moved feature: its package, not a module inside it.

        Args:
            target: The dotted name imported.
            allowed: Whether rule 2 lets an edge reach it.
        """
        assert through_public_api(target) is allowed

    def test_a_cycle_is_found(self) -> None:
        """Two edges in opposite directions are a cycle."""
        edges = {(Feature.BUILD, Feature.SCORE), (Feature.SCORE, Feature.BUILD)}

        assert set(_cycle(edges)) == {Feature.BUILD, Feature.SCORE}


class TestNothingMovedIsLeftOut:
    """A moved module reaches git, and so the wheel."""

    def test_no_source_module_is_ignored(self) -> None:
        """No `.gitignore` pattern matches a module of the package.

        The `build/` pattern for packaging output matched
        `features/build/` when the build feature moved there. Git then
        hid the package's new `__init__.py` files, and Poetry, which
        leaves an ignored file out of the wheel, built one where
        `from miri_py.features.build import BuildJob` failed.
        """
        git = shutil.which("git")
        if git is None or not (REPOSITORY_ROOT / ".git").exists():
            pytest.skip("needs a git checkout")

        listed = subprocess.run(  # noqa: S603
            [git, "ls-files", "--others", "--ignored", "--exclude-standard", "src"],
            cwd=REPOSITORY_ROOT,
            capture_output=True,
            text=True,
            check=True,
        ).stdout.split()

        assert [path for path in listed if path.endswith(".py")] == []
