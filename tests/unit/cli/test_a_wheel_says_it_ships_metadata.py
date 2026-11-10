"""A reader who has not been told miri exists never runs it.

Reported as C5 by a coding agent that used miri to write a real call.
It said plainly: "I'd never have run `miri consume` without being
told. What I check first is the package docstring, then the wheel's
metadata, then the README. None of them mentions MIRI."

`agent-metadata/README.md` cannot fix that. It lives inside the
directory you have to know about already, and the reporter found it
late. The two places an agent looks first are the package docstring
and the distribution's description, and both travel in the wheel.

So `miri generate` OFFERS the line rather than writing it. Those are
the publisher's own words, and editing them unasked is not this
command's business. What the tool owes them is knowing the sentence
exists and where it goes.
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest

SOURCE: Path = Path(__file__).resolve().parents[3] / "src/miri_py"


@pytest.mark.unit
class TestTheOfferIsMade:
    """`miri generate` names the line and where to put it."""

    def test_generate_offers_the_pointer(self) -> None:
        """The command the reader would run next, with their import name."""
        text = (SOURCE / "cli/commands/generate_cmd.py").read_text(encoding="utf-8")

        assert "ships agent metadata" in text
        assert "miri consume {import_name}" in text

    def test_it_names_both_places_an_agent_looks(self) -> None:
        """The docstring and the description, not just one.

        Naming only `__init__.py` would miss the wheel metadata, which
        is the second thing the reporter checked.
        """
        text = (SOURCE / "cli/commands/generate_cmd.py").read_text(encoding="utf-8")

        assert "__init__.py" in text
        assert "long description" in text

    def test_the_line_is_offered_and_not_written(self) -> None:
        """A publisher's docstring is theirs.

        If this ever starts editing source, it has to be behind a flag
        the publisher set, and this test should be the thing that
        notices.
        """
        text = (SOURCE / "cli/commands/generate_cmd.py").read_text(encoding="utf-8")

        assert "Offered rather than applied" in text


@pytest.mark.unit
class TestWePractiseIt:
    """Our own package carries the pointer it tells others to add."""

    def test_the_package_docstring_says_so(self) -> None:
        """A tool that does not take its own advice is not advice."""
        docstring = (SOURCE / "__init__.py").read_text(encoding="utf-8")

        assert "miri consume miri_py" in docstring

    def test_the_pointer_names_the_import_name(self) -> None:
        """`miri-py` is the distribution; `miri_py` is what you pass.

        The reporter's SDK carried its project name in the one place
        that named anything, which was neither the import name nor the
        PyPI name, so there was nothing to pass to the tool.
        """
        docstring = (SOURCE / "__init__.py").read_text(encoding="utf-8")
        pointer = re.search(r"miri consume (\S+)", docstring)

        assert pointer is not None
        assert pointer.group(1).rstrip("`.") == SOURCE.name
