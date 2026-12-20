"""The generated import block must pass the producer's own linter.

`miri generate` appended the discovery imports to the end of the package
`__init__.py` with `# noqa: F401,E402`. Many projects forbid new lint
suppressions, and one reporter's pre-commit gate blocks them outright,
so the generated file failed their CI and could not be taken as written.

Both suppressions are now unnecessary rather than silenced:

- F401 is answered by the template, which re-exports explicitly as
  `name as name`. That is the convention every linter recognises for a
  deliberate re-export.
- E402 is answered here, by inserting the block after the last top-level
  import instead of after everything in the file.

The `__future__` case is the one that would be silently wrong: a
`from __future__` import must remain the first statement, or the module
raises at import.
"""

from __future__ import annotations

from pathlib import Path
from typing import Final

import pytest

from miri_py.features.generate.engine.generation.documents import _with_import_block

BLOCK: Final[str] = (
    "\n# MIRI discovery APIs (generated)\n"
    "from ._miri import (\n    get_docs_dir as get_docs_dir,\n)\n"
)

MARKER: Final[str] = "from ._miri import"


@pytest.mark.unit
class TestTheBlockLandsWhereImportsBelong:
    """Placement is what makes the E402 suppression unnecessary."""

    def test_it_follows_the_existing_imports(self) -> None:
        """The regression: it was appended below the code."""
        source = '"""D."""\n\nimport os\n\nX = 1\n'

        result = _with_import_block(source, BLOCK)

        assert result.index(MARKER) < result.index("X = 1")
        assert result.index("import os") < result.index(MARKER)

    def test_it_follows_a_docstring_when_there_are_no_imports(self) -> None:
        """A docstring must stay the first statement."""
        result = _with_import_block('"""D."""\n', BLOCK)

        assert result.startswith('"""D."""')
        assert MARKER in result

    def test_a_future_import_stays_first(self) -> None:
        """`from __future__` must precede every other statement.

        Inserting above it would make the module raise on import, which
        is a worse outcome than the lint warning this all started as.
        """
        source = '"""D."""\n\nfrom __future__ import annotations\n\nX = 1\n'

        result = _with_import_block(source, BLOCK)

        assert result.index("__future__") < result.index(MARKER)


@pytest.mark.unit
class TestItNeverLosesTheExistingFile:
    """Rewriting someone's `__init__.py` has to be conservative."""

    @pytest.mark.parametrize(
        "source",
        ['"""D."""\n\nimport os\n\nX = 1\n', '"""D."""\n', "X = 1\n", ""],
        ids=["full", "docstring", "code-only", "empty"],
    )
    def test_the_block_is_always_inserted(self, source: str) -> None:
        """Every shape gets the imports, wherever they end up."""
        assert MARKER in _with_import_block(source, BLOCK)

    def test_existing_code_survives(self) -> None:
        """Nothing the producer wrote may be dropped."""
        source = '"""D."""\n\nimport os\n\nX = 1\n\n\ndef helper():\n    return X\n'

        result = _with_import_block(source, BLOCK)

        for line in ("import os", "X = 1", "def helper():", "    return X"):
            assert line in result

    def test_an_unparseable_file_still_gets_the_block(self) -> None:
        """A syntax error is the producer's problem, not a reason to skip.

        Appending is the only safe placement when the tree cannot be
        read, and it is what the old code always did.
        """
        result = _with_import_block("def broken(:\n", BLOCK)

        assert MARKER in result
        assert "def broken(:" in result


@pytest.mark.unit
class TestNoSuppressionsAreGenerated:
    """The reporter's gate blocks any new `noqa`."""

    def test_the_block_carries_no_noqa(self) -> None:
        """It carried `# noqa: F401,E402` before."""
        from miri_py.features.generate.engine.generation.templates import (
            ArtifactTemplate,
        )

        assert "noqa" not in ArtifactTemplate.DISCOVERY_IMPORT_BLOCK.read()

    def test_the_block_re_exports_explicitly(self) -> None:
        """`name as name` is what makes F401 not fire.

        Without it the names look unused and the suppression comes back.
        """
        from miri_py.features.generate.engine.generation.templates import (
            ArtifactTemplate,
        )

        text = ArtifactTemplate.DISCOVERY_IMPORT_BLOCK.read()

        assert "get_docs_dir as get_docs_dir" in text


@pytest.mark.unit
class TestTheGeneratorUsesThePlacement:
    """The helper is only worth having if the caller calls it.

    Written after a mutation test: reverting the generator's import
    writer (now `add_discovery_import`) to append failed none of the tests above, because they all call
    `_with_import_block` directly. A helper nothing is proven to use is
    a helper that can be bypassed in one line.
    """

    def test_a_generated_init_places_the_block_above_the_code(
        self, tmp_path: Path
    ) -> None:
        """End to end, through the real generator."""
        from miri_py.features.generate.engine.generator import MetadataGenerator

        package = tmp_path / "lp"
        package.mkdir(parents=True)
        (package / "__init__.py").write_text(
            '"""A package."""\n\nimport json\n\nVERSION = "0.1.0"\n'
        )
        (tmp_path / "pyproject.toml").write_text(
            '[project]\nname = "lp"\nversion = "0.1.0"\n' 'requires-python = ">=3.11"\n'
        )

        MetadataGenerator(tmp_path).add_discovery_import()

        written = (package / "__init__.py").read_text()
        assert MARKER in written
        assert written.index("import json") < written.index(MARKER)
        assert written.index(MARKER) < written.index('VERSION = "0.1.0"')
        assert "noqa" not in written
