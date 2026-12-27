"""miri calls no model, and an import of a model SDK fails the build.

Every score report says `linter.uses_model: false`, and `--describe` says
`uses_model: false` on every command. Both are claims about the code, and
this test is what keeps them true: a module under a shipped source root
that imports a model provider's SDK fails it (step M1, decision D15 in
`docs/project/shared-layout/plan.md`).

The code is read with `ast`, not searched as text, so a docstring, a
comment or a string that mentions a provider's name does not trip it,
and an import spelled across lines, aliased or made through
`importlib.import_module("...")` does.
"""

from __future__ import annotations

import ast
from pathlib import Path
from typing import Final

import pytest

from tests.unit.test_every_source_root_is_gated import ROOT, SOURCE_ROOTS

#: Top-level packages of model providers' SDKs and of the frameworks that
#: wrap them. A name matches itself and anything under it.
MODEL_SDKS: Final[tuple[str, ...]] = (
    "anthropic",
    "openai",
    "google.generativeai",
    "google.genai",
    "mistralai",
    "cohere",
    "ollama",
    "litellm",
    "langchain",
    "llama_index",
    "transformers",
    "vertexai",
    "groq",
    "together",
    "replicate",
)
#: Packages whose every name is a model SDK: `langchain_openai`,
#: `langchain_core` and the rest.
MODEL_SDK_PREFIXES: Final[tuple[str, ...]] = ("langchain",)
#: The callables that import a module named by a string.
DYNAMIC_IMPORTERS: Final[frozenset[str]] = frozenset({"import_module", "__import__"})
PACKAGE_SEPARATOR: Final[str] = "."
PROBE_MODULE: Final[str] = "probe.py"


def is_model_sdk(module: str) -> bool:
    """Whether a module name belongs to a model SDK.

    Args:
        module: A dotted module name, as an import spells it.

    Returns:
        True for a listed SDK or anything under it, and for any package
        whose name starts with a listed prefix.
    """
    if module.startswith(MODEL_SDK_PREFIXES):
        return True
    return any(
        module == sdk or module.startswith(sdk + PACKAGE_SEPARATOR)
        for sdk in MODEL_SDKS
    )


def _dynamic_target(node: ast.Call) -> str | None:
    """The module a call imports by name, when it is one that does.

    Args:
        node: A call.

    Returns:
        The literal module name of `importlib.import_module("x")`,
        `import_module("x")` or `__import__("x")`; None for any other call
        or for a name that is not a string literal.
    """
    func = node.func
    name = func.attr if isinstance(func, ast.Attribute) else getattr(func, "id", "")
    if name not in DYNAMIC_IMPORTERS or not node.args:
        return None
    first = node.args[0]
    if not isinstance(first, ast.Constant) or not isinstance(first.value, str):
        return None
    return first.value


def imported_modules(tree: ast.AST) -> list[tuple[int, str]]:
    """Every module a parsed source file imports, with the line it is on.

    Args:
        tree: The parsed file.

    Returns:
        (line, module) pairs, in walk order. A relative import names no
        outside package and is left out. A `from` import yields its
        module and, for each name it takes, that name under the module.
    """
    found: list[tuple[int, str]] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            found.extend((node.lineno, alias.name) for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module and not node.level:
            # `from google import genai` imports `google.genai`, so each
            # imported name is a candidate submodule as well.
            found.append((node.lineno, node.module))
            found.extend(
                (node.lineno, f"{node.module}{PACKAGE_SEPARATOR}{alias.name}")
                for alias in node.names
            )
        elif isinstance(node, ast.Call) and (target := _dynamic_target(node)):
            found.append((node.lineno, target))
    return found


def model_imports(root: Path) -> list[str]:
    """Every import of a model SDK in the Python files under a folder.

    Args:
        root: A source folder.

    Returns:
        `path:line: module` for each, the path relative to `root`.
    """
    offenders: list[str] = []
    for path in sorted(root.rglob("*.py")):
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        offenders.extend(
            f"{path.relative_to(root).as_posix()}:{line}: {module}"
            for line, module in imported_modules(tree)
            if is_model_sdk(module)
        )
    return offenders


@pytest.mark.unit
@pytest.mark.parametrize("source_root", SOURCE_ROOTS)
def test_no_shipped_module_imports_a_model_sdk(source_root: str) -> None:
    """Nothing miri ships imports a model provider's SDK.

    Args:
        source_root: A repo-relative folder of shipped Python.
    """
    offenders = model_imports(ROOT / source_root)

    assert not offenders, (
        f"{source_root} imports a model SDK, so `uses_model: false` in the "
        "score report and in --describe would be false:\n" + "\n".join(offenders)
    )


@pytest.mark.unit
@pytest.mark.parametrize(
    "source",
    [
        "import anthropic\n",
        "import openai as client\n",
        "from google import genai\n",
        "from google.generativeai import GenerativeModel\n",
        "from langchain_openai import ChatOpenAI\n",
        "import os\n\ndef load():\n    import mistralai\n",
        "import importlib\nimportlib.import_module('litellm')\n",
        "__import__('ollama')\n",
    ],
)
def test_an_import_of_a_model_sdk_is_caught(tmp_path: Path, source: str) -> None:
    """Each way of spelling the import is found.

    Args:
        tmp_path: A folder to write the module into.
        source: The module's text.
    """
    (tmp_path / PROBE_MODULE).write_text(source, encoding="utf-8")

    assert model_imports(tmp_path)


@pytest.mark.unit
@pytest.mark.parametrize(
    "source",
    [
        '"""Unlike a client of anthropic or openai, this calls no model."""\n',
        "# import anthropic\n",
        "PROVIDERS = ('anthropic', 'openai')\n",
        "from . import openai\n",
        "import openapi_spec_validator\n",
        "import cohere_adjacent\n",
    ],
)
def test_a_mention_is_not_an_import(tmp_path: Path, source: str) -> None:
    """A name in prose, a string or a relative import trips nothing.

    Args:
        tmp_path: A folder to write the module into.
        source: The module's text.
    """
    (tmp_path / PROBE_MODULE).write_text(source, encoding="utf-8")

    assert not model_imports(tmp_path)
