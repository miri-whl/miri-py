"""The producer server's prose ships as files, and every file is read.

The instructions and the two prompts moved out of Python constants into
`src/miri_py/app/mcp/texts/`. A text named in code with no file would fail
when the server starts, and a file no code reads is prose nobody sends, so
the two lists are checked against each other here.
"""

from __future__ import annotations

from pathlib import Path
from typing import Final

import pytest

from miri_py.app.mcp import texts
from miri_py.app.mcp.texts import TEXT_SUFFIX, Text, load

TEXTS_DIR: Final[Path] = Path(texts.__file__).parent


@pytest.mark.unit
class TestEveryTextIsAFile:
    """The enum and the folder name the same texts."""

    def test_every_member_has_its_file(self) -> None:
        """A text the code names must be there to read."""
        for text in Text:
            assert (TEXTS_DIR / f"{text.value}{TEXT_SUFFIX}").is_file(), text

    def test_every_file_is_a_member(self) -> None:
        """A file no member names is prose the server never sends."""
        on_disk = {path.stem for path in TEXTS_DIR.glob(f"*{TEXT_SUFFIX}")}
        assert on_disk == {text.value for text in Text}

    @pytest.mark.parametrize("text", list(Text))
    def test_a_text_loads_without_its_final_newline(self, text: Text) -> None:
        """The file ends with a newline; the text the agent reads does not."""
        loaded = load(text)

        assert loaded.strip()
        assert not loaded.endswith("\n")
