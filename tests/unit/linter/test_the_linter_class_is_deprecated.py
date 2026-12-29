"""`MIRILinter` is deprecated in 0.12.0 and goes in 0.14.0.

The class carries a PEP 702 marker, which is what puts it in the
migration guide `generate` writes.
"""

from __future__ import annotations

from pathlib import Path
from typing import Final

import pytest

from miri_py.core.deprecation_scanner import DeprecationScanner
from miri_py.linter import main as linter_main

REMOVED_IN: Final[str] = "0.14.0"
LINTER_NAME: Final[str] = "miri_py.linter.main.MIRILinter"
CLASS_REPLACEMENT: Final[str] = "score_wheel"


@pytest.mark.unit
class TestTheClass:
    """`MIRILinter` itself carries the deprecation, with its dates."""

    def test_constructing_it_warns(self) -> None:
        """PEP 702: the marker warns at the call, naming the way out."""
        with pytest.warns(DeprecationWarning, match=REMOVED_IN) as caught:
            linter_main.MIRILinter()

        assert CLASS_REPLACEMENT in str(caught[0].message)

    def test_the_scanner_reads_the_replacement_and_the_release(self) -> None:
        """What `generate` derives the guide's entry from.

        MIRI-PY-028 needs both read off the message, and MIRI-PY-031
        needs the replacement in api_index, which `score_wheel` is.
        """
        source = Path(linter_main.__file__).read_text(encoding="utf-8")
        markers = DeprecationScanner().scan_source(
            source, "miri_py.linter.main", "main.py"
        )

        assert [marker.qualified_name for marker in markers] == [LINTER_NAME]
        assert markers[0].replacement == CLASS_REPLACEMENT
        assert markers[0].removal_version == REMOVED_IN
