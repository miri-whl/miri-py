"""`miri generate` says which examples folder it reads.

Examples ship inside the import package, so a consumer who installs the
wheel can open them. A project with `examples/` beside `src/` was told to
"add runnable files under examples/", which it had done.
"""

from __future__ import annotations

from pathlib import Path
from typing import Final

import pytest

from miri_py.features.generate.engine.generator import MetadataGenerator

EXAMPLE: Final[str] = (
    '"""Greet one person."""\n\nfrom demo import greet\n\nprint(greet("Ada"))\n'
)


def _project(root: Path) -> Path:
    """A src-layout project with a package and no examples.

    Args:
        root: Where to put it.

    Returns:
        The package directory.
    """
    package = root / "src" / "demo"
    package.mkdir(parents=True)
    (package / "__init__.py").write_text('"""Greets people."""\n')
    (root / "pyproject.toml").write_text('[project]\nname = "demo"\nversion = "1.0"\n')
    return package


def _refusal(root: Path) -> str:
    """Why no usage patterns were written.

    Args:
        root: The project.

    Returns:
        The error's message.
    """
    with pytest.raises(ValueError, match="no usage patterns") as refused:
        MetadataGenerator(root).generate_usage_patterns()
    return str(refused.value)


@pytest.mark.unit
class TestTheMessageNamesTheFolder:
    """The advice is one the reader can follow as it is written."""

    def test_root_examples_are_told_where_to_move(self, tmp_path: Path) -> None:
        """Both folders are named: the one found, and the one read.

        Args:
            tmp_path: Holds the project.
        """
        _project(tmp_path)
        (tmp_path / "examples").mkdir()
        (tmp_path / "examples" / "quickstart.py").write_text(EXAMPLE)
        assert "Move the files in examples/ to src/demo/examples/" in _refusal(tmp_path)

    @pytest.mark.parametrize("folder", ["", "examples"])
    def test_no_example_files_asks_for_some(self, tmp_path: Path, folder: str) -> None:
        """Without a Python file at the root there is nothing to move.

        Args:
            tmp_path: Holds the project.
            folder: An empty folder at the root, or none.
        """
        _project(tmp_path)
        (tmp_path / folder).mkdir(exist_ok=True)
        message = _refusal(tmp_path)
        assert "Add runnable files under src/demo/examples/" in message
        assert "Move" not in message

    def test_the_named_folder_is_the_one_read(self, tmp_path: Path) -> None:
        """Following the advice writes the document.

        Args:
            tmp_path: Holds the project.
        """
        package = _project(tmp_path)
        (package / "examples").mkdir()
        (package / "examples" / "quickstart.py").write_text(EXAMPLE)
        generator = MetadataGenerator(tmp_path)
        generator.generate_usage_patterns()
        assert (generator.output_dir / "usage-patterns.json").is_file()
