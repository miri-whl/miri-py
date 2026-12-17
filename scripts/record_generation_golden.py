"""Record what the generator and the AST parser produce today.

The proof bar for a structural refactor in this repo is a behavioural
golden: capture every byte the code emits before the change, and require
zero diff after. `wheel_structure.py` was split that way and the golden
caught three unintended changes that the test suite did not.

`core/generator.py` and `parsers/ast_parser.py` are next, and they are
the two files where a silent behaviour change is hardest to notice —
their output is metadata nobody reads by hand.

Run before a refactor to write the golden, and never again after; the
test compares against the committed file.
"""

from __future__ import annotations

import json
import shutil
import sys
import tempfile
from dataclasses import asdict, is_dataclass
from enum import Enum
from pathlib import Path
from typing import Any, Final

from pydantic import BaseModel

ROOT = Path(__file__).resolve().parent.parent
GOLDEN = ROOT / "tests" / "fixtures" / "generation_corpus"
# The parser corpus is a *frozen copy* of these sources, not the live
# files. Parsing the live tree would make the golden fail whenever any
# corpus file is edited for an unrelated reason — including the very
# refactors this golden exists to guard. Snapshot once; compare forever.
CORPUS_SOURCES = GOLDEN / "sources"

# A spread of real shapes: a package with a CLI, one with none, deep
# nesting, dataclasses, pydantic models, enums, async, and decorators.
PARSER_CORPUS = [
    "src/miri_py/linter/wheel_path.py",
    "src/miri_py/linter/wheel_filename.py",
    "src/miri_py/linter/discovery_policy.py",
    "src/miri_py/cli/deprecations.py",
    "src/miri_py/core/models.py",
    "src/miri_py/core/generator.py",
    "src/miri_py/parsers/ast_parser.py",
    "src/miri_py/linter/main.py",
    "src/miri_py/mcp/envelope.py",
    "src/miri_py/consume/brief/builder.py",
    "src/miri_py/linter/rules/validators/wheel/archive.py",
    "src/miri_py/linter/checks/registry.py",
]


def _stable(value: Any) -> Any:
    """A value with everything machine-specific removed.

    Absolute paths, timestamps and durations differ per run and per
    machine; keeping them would make the golden a test of the clock.

    Args:
        value: Any recorded value.

    Returns:
        The value with paths made relative and volatile keys dropped.
    """
    volatile = {"generated_at", "timestamp", "created_at", "duration", "elapsed"}
    # Normalise models to plain data on BOTH sides. Falling back to
    # json.dumps(default=str) instead would record a model's repr, which
    # never equals the live object it is compared against — the golden
    # would fail on the first run and teach nothing.
    if is_dataclass(value) and not isinstance(value, type):
        return _stable(asdict(value))
    if isinstance(value, BaseModel):
        # by_alias: this is how every published document is dumped
        # (see ManifestBuilder), so the golden must record the same
        # keys a consumer would actually read.
        return _stable(value.model_dump(mode="json", by_alias=True))
    if isinstance(value, Enum):
        return _stable(value.value)
    if isinstance(value, set | frozenset):
        return sorted(_stable(v) for v in value)
    if isinstance(value, dict):
        return {k: _stable(v) for k, v in sorted(value.items()) if k not in volatile}
    if isinstance(value, list):
        return [_stable(v) for v in value]
    if isinstance(value, Path):
        value = str(value)
    if isinstance(value, str) and str(ROOT) in value:
        return value.replace(str(ROOT), "<root>")
    return value


def record_parser() -> dict[str, Any]:
    """Every AST analysis result for the corpus.

    Returns:
        Source path to its full analysis, path-stabilised.
    """
    from miri_py.features.generate.engine.parsers.ast_parser import MiriASTParser

    parser = MiriASTParser()
    out: dict[str, Any] = {}
    for relative in PARSER_CORPUS:
        frozen = CORPUS_SOURCES / Path(relative).name
        if not frozen.exists():
            continue
        out[Path(relative).name] = _stable(parser.analyze_file(frozen))
    return out


def freeze_corpus() -> int:
    """Copy the corpus sources into the fixtures directory.

    Run once. Re-running would re-freeze whatever the tree currently
    holds, which is how a golden quietly stops guarding anything.

    Returns:
        How many files were frozen.
    """
    CORPUS_SOURCES.mkdir(parents=True, exist_ok=True)
    count = 0
    for relative in PARSER_CORPUS:
        source = ROOT / relative
        if not source.exists():
            continue
        (CORPUS_SOURCES / Path(relative).name).write_text(source.read_text())
        count += 1
    return count


# Docstrings covering every format the parser claims to read, plus the
# shapes that broke it before: an empty one, one with only a summary, a
# doctest, a fenced block, and raises with no description.
DOCSTRING_CORPUS: Final[tuple[str, ...]] = (
    "",
    "One line only.",
    """Summarise.

    A longer description that runs
    over two lines.

    Args:
        alpha (int): The first one.
        beta: The second, unannotated.

    Returns:
        str: What comes back.

    Raises:
        ValueError: When alpha is negative.
        OSError:

    Example:
        >>> f(1)
        'one'
    """,
    """NumPy style.

    Parameters
    ----------
    alpha : int
        The first one.

    Returns
    -------
    str
        What comes back.
    """,
    """Sphinx style.

    :param alpha: The first one.
    :type alpha: int
    :returns: What comes back.
    :rtype: str
    :raises ValueError: When alpha is negative.
    """,
    """Has a fenced block.

    ```python
    result = f(1)
    ```
    """,
)


def record_docstrings() -> dict[str, Any]:
    """Every docstring parse in the corpus.

    Returns:
        Index to its parsed result.
    """
    from miri_py.features.generate.engine.parsers.docstring_parser import (
        DocstringParser,
    )

    parser = DocstringParser()
    return {
        str(index): _stable(parser.parse_docstring(docstring))
        for index, docstring in enumerate(DOCSTRING_CORPUS)
    }


def _sample_project(root: Path) -> None:
    """Write a small but realistic project into an empty directory.

    Args:
        root: Directory to populate.
    """
    pkg = root / "src" / "sampkg"
    pkg.mkdir(parents=True)
    (root / "pyproject.toml").write_text(
        '[project]\nname = "sampkg"\nversion = "1.2.3"\n'
        'description = "a sample"\nrequires-python = ">=3.11"\n'
    )
    (root / "README.md").write_text("# sampkg\n\nA sample.\n")
    # "Small but realistic" has to include examples: a MIRI package
    # ships them, and a sample without them exercised only the path
    # where the generator has nothing to extract.
    examples = pkg / "examples"
    examples.mkdir()
    (examples / "quickstart.py").write_text(
        '"""Quickstart: call the package once and print what came back."""\n\n\ndef main() -> None:\n    """Run the example."""\n    print("ok")\n\n\nif __name__ == "__main__":\n    main()\n'
    )
    (pkg / "__init__.py").write_text('"""Sample package."""\n\n__version__ = "1.2.3"\n')
    (pkg / "core.py").write_text(
        '"""Core operations."""\n\n'
        "from dataclasses import dataclass\n\n\n"
        "@dataclass(frozen=True)\n"
        "class Widget:\n"
        '    """A widget.\n\n    Attributes:\n        size: How big.\n    """\n\n'
        "    size: int = 0\n\n"
        "    def doubled(self) -> int:\n"
        '        """Twice the size.\n\n        Returns:\n            The double.\n        """\n'
        "        return self.size * 2\n\n\n"
        "def build(size: int = 1) -> Widget:\n"
        '    """Make a widget.\n\n    Args:\n        size: How big.\n\n'
        '    Returns:\n        The widget.\n    """\n'
        "    return Widget(size=size)\n\n\n"
        # Every parameter kind, so the golden covers what the analysis
        # used to drop: only `label` was recorded before, and the
        # manifest disagreed with inspect.signature for the rest.
        "def configure(source, /, label, *extra, strict, retries=3, **options):\n"
        '    """Configure a widget.\n\n    Args:\n        source: Where from.\n'
        "        label: What to call it.\n        extra: More sources.\n"
        "        strict: Fail on the first problem.\n        retries: How many.\n"
        '        options: Anything else.\n\n    Returns:\n        Nothing.\n    """\n'
        "    return None\n"
    )
    (pkg / "cli.py").write_text(
        '"""Command line surface."""\n\n'
        "import click\n\n\n"
        '@click.command()\n@click.option("--loud", is_flag=True)\n'
        "def main(loud: bool) -> None:\n"
        '    """Run it.\n\n    Args:\n        loud: Shout.\n    """\n'
        '    print("hi")\n'
    )


def record_generator() -> dict[str, Any]:
    """Every file the generator writes for the sample project.

    Returns:
        Output filename to its parsed content, path-stabilised.
    """
    from miri_py.features.generate.engine.generator import MetadataGenerator

    recorded: dict[str, Any] = {}
    with tempfile.TemporaryDirectory() as tmp:
        project = Path(tmp) / "proj"
        project.mkdir()
        _sample_project(project)

        generator = MetadataGenerator(project_path=project)
        results = generator.generate_all_metadata(include_api_graph=True)
        recorded["__results__"] = _stable(results)

        for produced in sorted(project.rglob("agent-metadata/*")):
            key = produced.name
            text = produced.read_text()
            try:
                recorded[key] = _stable(json.loads(text))
            except json.JSONDecodeError:
                recorded[key] = _stable(text.replace(str(project), "<proj>"))
        shutil.rmtree(project, ignore_errors=True)
    return recorded


def main() -> int:
    """Write both goldens.

    Returns:
        Process exit code.
    """
    GOLDEN.mkdir(parents=True, exist_ok=True)
    if not CORPUS_SOURCES.exists() or "--refreeze" in sys.argv:
        print(f"froze {freeze_corpus()} corpus sources")
    parser_golden = record_parser()
    generator_golden = record_generator()
    docstring_golden = record_docstrings()

    (GOLDEN / "ast_parser_golden.json").write_text(
        json.dumps(parser_golden, indent=2, sort_keys=True, default=str) + "\n"
    )
    (GOLDEN / "generator_golden.json").write_text(
        json.dumps(generator_golden, indent=2, sort_keys=True, default=str) + "\n"
    )
    (GOLDEN / "docstring_golden.json").write_text(
        json.dumps(docstring_golden, indent=2, sort_keys=True, default=str) + "\n"
    )
    print(f"docstrings  : {len(docstring_golden)} parses recorded")
    print(f"ast_parser  : {len(parser_golden)} files recorded")
    print(f"generator   : {len(generator_golden)} outputs recorded")
    for key in sorted(generator_golden):
        print(f"                {key}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
