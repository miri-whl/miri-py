"""`miri init` then `miri generate` must leave one import block.

Both commands put the §6.1 discovery names into a package's
`__init__.py`, and until this test they did it from two different
spellings: `cli/init.py` built a block from its own six-name list under
one marker comment, and the generator wrote a seven-name template under
another. The injection is guarded by "is the marker already present",
so the second command never saw the first's block and appended its own.

Every project that ran both commands — which is the sequence the
getting-started guide prescribes — got twenty lines importing one
module twice, one block short a name and carrying a `# noqa: F401,E402`
that the other had been rewritten to avoid.

Nothing failed. The duplicate imports are legal Python, the names
resolve, and MIRI-PY-036 found all seven. It was only visible by
reading the file the tool had written.
"""

from __future__ import annotations

from pathlib import Path
from typing import Final

import pytest

from miri_py.features.generate.engine.generation.templates import (
    ArtifactTemplate,
    discovery_marker,
)
from miri_py.features.init.service import import_block

PACKAGE_INIT: Final[str] = '"""A package."""\n\n__all__ = ["thing"]\n\n\nthing = 1\n'


@pytest.mark.unit
class TestOneBlockOnly:
    """The marker and the block have to come from the same place."""

    def test_the_block_carries_the_marker_the_generator_looks_for(self) -> None:
        """The guard that stops a second append.

        `discovery_marker()` is the block's own first non-empty line,
        so a block written from anywhere else has to be that same
        block or the guard matches nothing.
        """
        assert discovery_marker() in import_block()

    def test_appending_twice_is_idempotent(self, tmp_path: Path) -> None:
        """Running both commands leaves one block.

        Simulated at the seam that mattered: the text the scaffolder
        appends, and the guard the generator applies to it.
        """
        init_file = tmp_path / "__init__.py"
        init_file.write_text(PACKAGE_INIT)

        text = init_file.read_text() + import_block()
        if discovery_marker() not in text:  # pragma: no cover - the defect
            text += import_block()
        init_file.write_text(text)

        assert init_file.read_text().count(discovery_marker()) == 1

    def test_every_shipped_discovery_name_is_imported(self) -> None:
        """Seven, not six.

        `get_usage_guide` is one of the §6.1 functions the generator
        writes into `_miri.py`, and the scaffolder's hand-kept list had
        never included it. Read off the block now, so a name added to
        one is added to both.
        """
        names = [
            line.strip().rstrip(",").split(" as ", 1)[0]
            for line in ArtifactTemplate.DISCOVERY_IMPORT_BLOCK.read().splitlines()
            if " as " in line
        ]

        assert "get_usage_guide" in names
        assert len(names) == len(set(names)) and len(names) == 7

    def test_the_block_needs_no_lint_suppression(self) -> None:
        """`name as name` is a re-export, so nothing is unused.

        The old block suppressed F401 instead, which hides a real
        unused import in the same file forever after.
        """
        assert "noqa" not in import_block()
