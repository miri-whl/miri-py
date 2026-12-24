"""Generated artifacts come from template files, and those files ship.

Every document this package writes used to be a string literal inside
the code that wrote it — a 70-line module template, an import block
assembled by concatenation, and a 45-line f-string README. They are
files under `miri_py/templates/` now.

Moving them created one failure mode that did not exist before: a wheel
built without its package data still imports fine and only fails when
someone runs `miri generate`. The tests here are the gate for that,
which is why one of them builds an actual wheel and reads from it rather
than trusting the source checkout.
"""

from __future__ import annotations

import ast
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path
from typing import Final

import pytest

from miri_py.features.generate.engine.generation.templates import (
    TEMPLATE_PACKAGE,
    ArtifactTemplate,
    discovery_marker,
    verify_all_present,
)
from miri_py.features.generate.engine.generator import MetadataGenerator

REPO_ROOT = Path(__file__).resolve().parents[4]
#: The build the test runs: Poetry's own, as the release does, into the
#: test's folder rather than the checkout's shared `dist/`.
POETRY: Final[str] = "poetry"
BUILD_ARGS: Final[tuple[str, ...]] = ("build", "--format", "wheel", "--output")

#: The package the generated discovery module is written into.
GENERATED_PACKAGE: Final[str] = "consumer"
GENERATED_MODULE: Final[str] = "_miri.py"
METADATA_FUNCTION: Final[str] = "get_agent_metadata"
#: What `get_agent_metadata` returns: documents keyed by filename, each a
#: JSON value of the module's own `JsonValue` type.
METADATA_ANNOTATION: Final[str] = "dict[str, JsonValue]"
#: The name the module must never use: miri's code holds no `Any`, and the
#: module it writes into other packages holds none either.
FORBIDDEN_NAME: Final[str] = "Any"
#: mypy at its strictest, with no config file, so the project's own
#: settings neither loosen nor break the check.
MYPY_ARGS: Final[tuple[str, ...]] = (
    "-m",
    "mypy",
    "--strict",
    "--no-incremental",
    "--config-file=",
    "--python-version",
    "3.11",
)
#: The rule set house-rules lints its own generated module with, without
#: its ignores, and nothing read from the project's config.
RUFF_CHECK_ARGS: Final[tuple[str, ...]] = (
    "-m",
    "ruff",
    "check",
    "--isolated",
    "--no-cache",
    "--select",
    "E,W,F,UP,B,SIM,I,ANN,S,C4",
    "--target-version",
    "py311",
    "--line-length",
    "88",
)
RUFF_FORMAT_ARGS: Final[tuple[str, ...]] = (
    "-m",
    "ruff",
    "format",
    "--isolated",
    "--no-cache",
    "--check",
)


@pytest.mark.unit
def test_every_declared_template_can_be_read() -> None:
    """A template named in the enum must exist."""
    assert verify_all_present() == [], (
        "templates are missing from the installed package; the wheel was "
        "built without its package data"
    )


@pytest.mark.unit
@pytest.mark.parametrize("template", list(ArtifactTemplate), ids=lambda t: t.name)
def test_no_template_is_empty(template: ArtifactTemplate) -> None:
    """An empty template would generate an empty artifact, silently."""
    assert template.read().strip(), f"{template} is empty"


@pytest.mark.unit
def test_the_readme_template_declares_exactly_what_the_caller_supplies() -> None:
    """Template and call site must agree on the placeholder set.

    `render` uses `substitute`, not `safe_substitute`, so a placeholder
    the caller forgets raises here instead of writing a literal
    `${name}` into a published document. This test states the contract
    the caller is written against.
    """
    assert ArtifactTemplate.AGENT_README.placeholders() == {
        "package_name",
        "version",
        "inventory",
        "import_name",
    }


@pytest.mark.unit
def test_a_missing_value_is_refused_rather_than_written_out() -> None:
    """Half-rendered documents must not reach disk."""
    with pytest.raises(KeyError):
        ArtifactTemplate.AGENT_README.render(package_name="x")


@pytest.mark.unit
def test_the_discovery_templates_take_no_placeholders() -> None:
    """They are copied verbatim; a placeholder would be a silent literal."""
    assert ArtifactTemplate.DISCOVERY_MODULE.placeholders() == set()
    assert ArtifactTemplate.DISCOVERY_IMPORT_BLOCK.placeholders() == set()


@pytest.mark.unit
def test_the_marker_is_derived_from_the_block_it_guards() -> None:
    """Marker and block were two literals that could drift apart.

    The block is appended to `__init__.py` only when the marker is
    absent. Had the block's first line changed without the marker, the
    guard would match nothing and the block would be appended again on
    every single run.
    """
    marker = discovery_marker()
    assert marker
    assert marker in ArtifactTemplate.DISCOVERY_IMPORT_BLOCK.read()


@pytest.mark.unit
def test_the_discovery_module_template_is_valid_python() -> None:
    """It is written to disk as a module, so it must parse."""
    import ast

    ast.parse(ArtifactTemplate.DISCOVERY_MODULE.read())


@pytest.fixture
def generated_module(tmp_path: Path) -> Path:
    """The discovery module, written by the generator into a new package.

    Args:
        tmp_path: Where the package is made.

    Returns:
        The written `_miri.py`.
    """
    package = tmp_path / GENERATED_PACKAGE
    package.mkdir()
    (package / "__init__.py").write_text('"""A package."""\n', encoding="utf-8")
    (tmp_path / "pyproject.toml").write_text(
        f'[project]\nname = "{GENERATED_PACKAGE}"\nversion = "0.1.0"\n',
        encoding="utf-8",
    )
    MetadataGenerator(tmp_path).generate_discovery_module()
    return package / GENERATED_MODULE


def _run(args: tuple[str, ...], module: Path) -> subprocess.CompletedProcess[str]:
    """Run a checker from this interpreter's environment over one module.

    Args:
        args: The checker's module and arguments, after `python`.
        module: The file to check.

    Returns:
        The finished process, output captured.
    """
    return subprocess.run(
        [sys.executable, *args, module.name],
        cwd=module.parent,
        capture_output=True,
        text=True,
        check=False,
    )


@pytest.mark.unit
class TestTheGeneratedDiscoveryModule:
    """The module `miri generate` writes into a package must type-check.

    The template annotated `get_agent_metadata() -> dict`, after the
    standard's own example. A bare `dict` means `Any` inside to every
    caller, and mypy's `--strict` refuses it, so each producer that runs
    strict had to exempt the module miri wrote into its package. The
    module now defines its own JSON type, because it can't import miri's.
    """

    def test_the_metadata_is_annotated_as_documents_by_filename(
        self, generated_module: Path
    ) -> None:
        """`get_agent_metadata` returns `dict[str, JsonValue]`, not a bare `dict`.

        Args:
            generated_module: The module the generator wrote.
        """
        tree = ast.parse(generated_module.read_text(encoding="utf-8"))
        (function,) = (
            node
            for node in tree.body
            if isinstance(node, ast.FunctionDef) and node.name == METADATA_FUNCTION
        )

        assert function.returns is not None
        assert ast.unparse(function.returns) == METADATA_ANNOTATION

    def test_it_names_no_any(self, generated_module: Path) -> None:
        """No annotation in the module falls back to `Any`.

        Args:
            generated_module: The module the generator wrote.
        """
        tree = ast.parse(generated_module.read_text(encoding="utf-8"))
        names = {node.id for node in ast.walk(tree) if isinstance(node, ast.Name)}
        attributes = {
            node.attr for node in ast.walk(tree) if isinstance(node, ast.Attribute)
        }

        assert FORBIDDEN_NAME not in names | attributes

    def test_it_imports_without_its_type_names(self, generated_module: Path) -> None:
        """`JsonValue` exists only for type checkers; the import still works.

        The alias sits under `TYPE_CHECKING`, so importing the module must
        not evaluate any annotation that names it.

        Args:
            generated_module: The module the generator wrote.
        """
        result = subprocess.run(
            [sys.executable, "-c", "import _miri; _miri.get_agent_metadata()"],
            cwd=generated_module.parent,
            capture_output=True,
            text=True,
            check=False,
        )

        assert result.returncode == 0, result.stderr

    @pytest.mark.slow
    def test_it_passes_mypy_strict(self, generated_module: Path) -> None:
        """A producer running `mypy --strict` needs no exemption for it.

        Args:
            generated_module: The module the generator wrote.
        """
        result = _run(MYPY_ARGS, generated_module)

        assert result.returncode == 0, result.stdout + result.stderr

    @pytest.mark.slow
    def test_it_passes_ruff(self, generated_module: Path) -> None:
        """Lint and format both pass on the module exactly as written.

        Args:
            generated_module: The module the generator wrote.
        """
        checked = _run(RUFF_CHECK_ARGS, generated_module)
        formatted = _run(RUFF_FORMAT_ARGS, generated_module)

        assert checked.returncode == 0, checked.stdout + checked.stderr
        assert formatted.returncode == 0, formatted.stdout + formatted.stderr


@pytest.mark.slow
@pytest.mark.integration
def test_a_built_wheel_carries_every_template(tmp_path: Path) -> None:
    """The templates must be inside the wheel, not just the checkout.

    Reading them with `importlib.resources` means a path built from
    `__file__` would have worked in every test here and failed only for
    an installed user. This checks the artifact rather than the source
    tree.

    The test builds its own wheel. It used to read the newest wheel in
    the checkout's `dist/`, so in CI, where nothing had built one yet,
    it always skipped, and locally it judged whatever wheel was there,
    another project's included.

    Args:
        tmp_path: Where the wheel is built.
    """
    poetry = shutil.which(POETRY)
    if poetry is None:
        pytest.skip("poetry is not on PATH, so the wheel can't be built")
    subprocess.run(
        [poetry, *BUILD_ARGS, str(tmp_path)],
        cwd=REPO_ROOT,
        check=True,
        capture_output=True,
    )
    (wheel,) = tmp_path.glob("*.whl")

    names = set(zipfile.ZipFile(wheel).namelist())
    package_path = TEMPLATE_PACKAGE.replace(".", "/")
    for template in ArtifactTemplate:
        assert f"{package_path}/{template}" in names, (
            f"{template} is not in the wheel; check the package-data "
            f"configuration in pyproject.toml"
        )


@pytest.mark.unit
class TestScaffoldTemplates:
    """The `miri init` templates, extracted from Python string bodies.

    They were f-string bodies inside `core/templates.py` — Python source
    written as Python strings — so nothing highlighted, linted or
    parsed the code being generated, and every brace had to be escaped
    by hand.
    """

    SCAFFOLD = (
        ArtifactTemplate.QUICKSTART,
        ArtifactTemplate.EXAMPLES_INIT,
        ArtifactTemplate.DISCOVERY_APIS,
        ArtifactTemplate.PACKAGE_INIT,
        ArtifactTemplate.AUTHENTICATION,
        ArtifactTemplate.API_REFERENCE,
    )

    @pytest.mark.parametrize("template", SCAFFOLD, ids=lambda t: t.value)
    def test_every_placeholder_has_a_value(self, template: ArtifactTemplate):
        """A template asking for a name nobody supplies fails at render.

        `render` uses strict substitution, so the failure lands in front
        of whoever ran `miri init` rather than writing `${package_foo}`
        into their source tree.
        """
        from miri_py.features.init.engine import _name_forms

        assert template.placeholders() <= set(_name_forms("demo_pkg"))

    @pytest.mark.parametrize("template", SCAFFOLD, ids=lambda t: t.value)
    def test_a_rendered_template_carries_no_placeholder(
        self, template: ArtifactTemplate
    ):
        """Nothing shaped like `${name}` survives into generated output."""
        from miri_py.features.init.engine import _name_forms

        rendered = template.render(**_name_forms("demo_pkg"))

        assert "${" not in rendered, template.value

    @pytest.mark.parametrize(
        "template",
        [t for t in SCAFFOLD if t.value.endswith(".py.tmpl")],
        ids=lambda t: t.value,
    )
    def test_a_rendered_python_template_parses(self, template: ArtifactTemplate):
        """The generated source is valid Python.

        Unavailable while these were string bodies: the text was a
        literal inside a module that itself had to parse, so a broken
        scaffold parsed fine and failed for the user instead.
        """
        import ast

        from miri_py.features.init.engine import _name_forms

        ast.parse(template.render(**_name_forms("demo_pkg")))
