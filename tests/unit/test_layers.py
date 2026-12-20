"""The one-path layering: two thin fronts over one service layer.

The CLI (`miri_py.app.cli`, `app.serve` and each feature's `cli`) and the
MCP server (`miri_py.app.mcp` and each feature's `mcp`) are fronts. Both
call a feature's `service`, which calls the domain: each feature's
`engine`, `core`, and the rest. An edge the other way is how the two
fronts drift apart: a server that imports a CLI helper inherits its prints and
exits, and a domain module that imports the CLI cannot run without it.

The rules, read off each module's imports with `ast` so nothing is
imported to check them:

- a front never imports the other front;
- the service layer imports neither front;
- a domain package imports no front and no service;
- `miri_py/__main__.py` is the process entry point and may import the CLI.

The feature rules (core, edges between features, a CLI through its
service) are in `test_layout.py`.
"""

import ast
from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path
from typing import Final

import pytest

PACKAGE: Final[str] = "miri_py"
SOURCE_ROOT: Final[Path] = Path(__file__).resolve().parents[2] / "src" / PACKAGE
ENTRY_MODULE: Final[str] = f"{PACKAGE}.__main__"


class Layer(StrEnum):
    """Where a module sits in the one-path design."""

    CLI = "cli"
    SERVER = "server"
    SERVICE = "service"
    DOMAIN = "domain"
    ENTRY = "entry"
    #: A moved feature's `__init__.py`: it re-exports its own service,
    #: and any layer may import it, as the standard's rule 2 reaches
    #: another feature through it.
    API = "api"


# The layers each layer may not import. The entry point is absent: it
# wires the process together and may import anything.
FORBIDDEN: Final[dict[Layer, frozenset[Layer]]] = {
    Layer.CLI: frozenset({Layer.SERVER}),
    Layer.SERVER: frozenset({Layer.CLI}),
    Layer.SERVICE: frozenset({Layer.CLI, Layer.SERVER}),
    Layer.DOMAIN: frozenset({Layer.CLI, Layer.SERVER, Layer.SERVICE}),
}

# The one module allowed across a front, and the layer it may reach: the
# command that starts the server has to import it.
CROSSINGS: Final[dict[str, Layer]] = {
    f"{PACKAGE}.app.serve": Layer.SERVER,
}

#: `app/` holds the front ends by module: the Click group (`cli`) and the
#: command that starts the server (`serve`) are the CLI, and the server
#: (`mcp`) is the other front. The package itself imports nothing.
APP_PACKAGE: Final[str] = "app"
APP_MODULES: Final[dict[str, Layer]] = {
    "cli": Layer.CLI,
    "serve": Layer.CLI,
    "mcp": Layer.SERVER,
}

#: A feature moved into `features/<name>/` names its layers by module: its
#: CLI, its MCP tools and its service are fronts and the service; its
#: `__init__.py` is the public API (`Layer.API`).
FEATURES_PACKAGE: Final[str] = "features"
FEATURE_MODULES: Final[dict[str, Layer]] = {
    "cli": Layer.CLI,
    "mcp": Layer.SERVER,
    "service": Layer.SERVICE,
}


@dataclass(frozen=True)
class Violation:
    """One import that crosses the layers the wrong way.

    Attributes:
        module: The importing module's dotted name.
        line: The line of the import statement.
        target: The dotted name it imports.
        source_layer: The importing module's layer.
        target_layer: The imported module's layer.
    """

    module: str
    line: int
    target: str
    source_layer: Layer
    target_layer: Layer

    def __str__(self) -> str:
        """One readable line for the assertion message.

        Returns:
            The importing module, its line, and the edge it breaks.
        """
        return (
            f"{self.module}:{self.line} imports {self.target} "
            f"({self.source_layer} -> {self.target_layer})"
        )


def layer_of(module: str) -> Layer | None:
    """The layer a dotted module name belongs to.

    Args:
        module: A dotted module name.

    Returns:
        Its layer, or None when it lies outside this package.
    """
    parts = module.split(".")
    if parts[0] != PACKAGE:
        return None
    if module == ENTRY_MODULE:
        return Layer.ENTRY
    if len(parts) > 1 and parts[1] == APP_PACKAGE:
        if len(parts) == 2:
            return Layer.CLI
        return APP_MODULES.get(parts[2], Layer.CLI)
    if len(parts) > 2 and parts[1] == FEATURES_PACKAGE:
        if len(parts) == 3:
            return Layer.API
        return FEATURE_MODULES.get(parts[3], Layer.DOMAIN)
    return Layer.DOMAIN


def module_name(path: Path, root: Path) -> str:
    """The dotted name of a source file under the package root.

    Args:
        path: A `.py` file under `root`.
        root: The package directory.

    Returns:
        The module's dotted name; a package's `__init__` names the package.
    """
    parts = [PACKAGE, *path.relative_to(root).with_suffix("").parts]
    if parts[-1] == "__init__":
        parts.pop()
    return ".".join(parts)


def resolve_from(module: str, is_package: bool, node: ast.ImportFrom) -> str:
    """The absolute module a `from ... import` statement reads from.

    Args:
        module: The importing module's dotted name.
        is_package: Whether the importing file is a package `__init__`.
        node: The import statement.

    Returns:
        The absolute dotted name of the module imported from.
    """
    if node.level == 0:
        return node.module or ""
    anchor = module.split(".")
    # A package's `.` is the package itself; a module's `.` is its parent.
    drop = node.level - 1 if is_package else node.level
    base = anchor[: len(anchor) - drop]
    return ".".join([*base, node.module] if node.module else base)


def imported_names(
    module: str, is_package: bool, tree: ast.Module
) -> list[tuple[int, str]]:
    """Every module a source file imports, with the line it does so.

    A `from pkg import name` yields `pkg.name` as well as `pkg`, so
    `from miri_py.app import cli` is seen as importing the CLI.

    Args:
        module: The file's dotted name.
        is_package: Whether the file is a package `__init__`.
        tree: The file's parsed source.

    Returns:
        (line, dotted name) for each import target.
    """
    found: list[tuple[int, str]] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            found.extend((node.lineno, alias.name) for alias in node.names)
            continue
        if not isinstance(node, ast.ImportFrom):
            continue
        source = resolve_from(module, is_package, node)
        found.append((node.lineno, source))
        found.extend((node.lineno, f"{source}.{alias.name}") for alias in node.names)
    return found


def layer_violations(root: Path) -> list[Violation]:
    """Every import under a package root that breaks the layer rules.

    Args:
        root: The `miri_py` package directory to scan.

    Returns:
        The violations, in file order; empty when the layers hold.
    """
    violations: list[Violation] = []
    for path in sorted(root.rglob("*.py")):
        module = module_name(path, root)
        source_layer = layer_of(module)
        if source_layer is None or source_layer not in FORBIDDEN:
            continue
        forbidden = FORBIDDEN[source_layer]
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        is_package = path.name == "__init__.py"
        # One report per statement and layer: `from ..app.cli import a`
        # names both `app.cli` and `app.cli.a`.
        seen: set[tuple[int, Layer]] = set()
        for line, target in imported_names(module, is_package, tree):
            target_layer = layer_of(target)
            if target_layer not in forbidden or (line, target_layer) in seen:
                continue
            if CROSSINGS.get(module) is target_layer:
                continue
            seen.add((line, target_layer))
            violations.append(
                Violation(module, line, target, source_layer, target_layer)
            )
    return violations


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
    """The real package keeps its layers."""

    def test_no_import_crosses_the_layers(self) -> None:
        """Nothing under src/miri_py imports against the one-path rules."""
        violations = layer_violations(SOURCE_ROOT)

        assert not violations, "\n".join(str(v) for v in violations)

    def test_the_scan_sees_the_fronts(self) -> None:
        """The scan reads the CLI and the service layer, so a pass means something."""
        layers = {
            layer_of(module_name(path, SOURCE_ROOT))
            for path in SOURCE_ROOT.rglob("*.py")
        }

        assert {
            Layer.CLI,
            Layer.SERVER,
            Layer.SERVICE,
            Layer.DOMAIN,
            Layer.ENTRY,
        } <= layers

    def test_each_crossing_names_a_real_module(self) -> None:
        """An allowed crossing that no longer exists is stale, not harmless."""
        modules = {module_name(path, SOURCE_ROOT) for path in SOURCE_ROOT.rglob("*.py")}

        assert set(CROSSINGS) <= modules


class TestTheRules:
    """Each forbidden edge is caught, in every spelling of an import."""

    @pytest.mark.parametrize(
        ("relative", "source", "target_layer"),
        [
            (
                "features/score/service/run.py",
                "from miri_py.app import cli\n",
                Layer.CLI,
            ),
            (
                "features/score/service/run.py",
                "from ....app.cli import miri\n",
                Layer.CLI,
            ),
            (
                "features/score/service/run.py",
                "import miri_py.app.mcp.server\n",
                Layer.SERVER,
            ),
            ("app/cli.py", "from .mcp import server\n", Layer.SERVER),
            (
                "features/score/cli/score.py",
                "from ....app.mcp import TOOLS\n",
                Layer.SERVER,
            ),
            ("features/score/cli/score.py", "from ..mcp import score\n", Layer.SERVER),
            ("app/mcp/server.py", "from miri_py.app import cli\n", Layer.CLI),
            ("app/mcp/server.py", "from ... import app\n", Layer.CLI),
            ("features/build/mcp.py", "from .cli import build\n", Layer.CLI),
            (
                "linter/x.py",
                "from ..features.score.service import score\n",
                Layer.SERVICE,
            ),
            ("core/deep/y.py", "from ...app.cli import miri\n", Layer.CLI),
            ("core/mcp/x.py", "from ...app.mcp import TOOLS\n", Layer.SERVER),
            ("linter/__init__.py", "from ..app import cli\n", Layer.CLI),
            ("core/z.py", "def f():\n    from miri_py.app import x\n", Layer.CLI),
            (
                "features/doctor/engine/probes.py",
                "from ..service import run\n",
                Layer.SERVICE,
            ),
            ("features/doctor/service.py", "from .cli import doctor\n", Layer.CLI),
            (
                "features/doctor/engine/probes.py",
                "from ..mcp import doctor\n",
                Layer.SERVER,
            ),
        ],
    )
    def test_a_forbidden_import_is_caught(
        self, tmp_path: Path, relative: str, source: str, target_layer: Layer
    ) -> None:
        """A deliberately bad import shows up as one violation.

        Args:
            tmp_path: Where the scratch package is written.
            relative: The importing file's path in the package.
            source: Its text, holding one forbidden import.
            target_layer: The layer that import reaches.
        """
        root = tmp_path / PACKAGE
        _write(root, relative, source)

        violations = layer_violations(root)

        assert [v.target_layer for v in violations] == [target_layer]

    @pytest.mark.parametrize(
        ("relative", "source"),
        [
            ("__main__.py", "from .app.cli import main\n"),
            (
                "app/cli.py",
                "from ..features.score.service import score\nfrom ..linter import x\n",
            ),
            ("app/mcp/server.py", "from ...core.service import ServiceError\n"),
            ("app/mcp/tools.py", "from ...features.score import mcp as score\n"),
            ("app/serve.py", "from .mcp import server\n"),
            (
                "features/score/mcp.py",
                "from . import score_wheel\nfrom ...core.mcp.confirm import CONFIRMER\n",
            ),
            ("features/score/service/run.py", "from ..engine import runner\n"),
            ("linter/x.py", "from miri_framework.cli.output import ErrorCode\n"),
            ("linter/x.py", "from ..features.validate import SchemaLoader\n"),
            ("features/validate/__init__.py", "from .service import validate\n"),
        ],
    )
    def test_an_allowed_import_passes(
        self, tmp_path: Path, relative: str, source: str
    ) -> None:
        """Imports that follow the one-path design raise nothing.

        Args:
            tmp_path: Where the scratch package is written.
            relative: The importing file's path in the package.
            source: Its text, holding only allowed imports.
        """
        root = tmp_path / PACKAGE
        _write(root, relative, source)

        assert layer_violations(root) == []
