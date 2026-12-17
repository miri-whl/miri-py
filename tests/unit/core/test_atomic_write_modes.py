"""An atomic write must not change who can read the file.

`tempfile.mkstemp` creates at `0600` by design, and `os.replace` carries
that mode onto the destination. Every generated document therefore
arrived readable only by its owner, and an existing `__init__.py` that
had been `0644` silently became `0600`. The modes are then recorded in
the wheel, so a build step running as another user could not read them.

Nothing noticed because a mode is invisible to every assertion about
content, and the file is correct in every other respect.
"""

from __future__ import annotations

import os
import stat
from pathlib import Path
from typing import Final

import pytest

from miri_py.features.generate.engine.generation.atomic import (
    atomic_write_json,
    atomic_write_text,
)

#: A deliberately non-default mode, so a pass cannot come from the umask
#: happening to agree.
GROUP_READABLE: Final[int] = 0o640
OWNER_ONLY: Final[int] = 0o600
WORLD_READABLE: Final[int] = 0o644


def _mode(path: Path) -> int:
    """The file's permission bits.

    Args:
        path: The file to inspect.

    Returns:
        The mode, masked to permission bits.
    """
    return stat.S_IMODE(path.stat().st_mode)


@pytest.mark.unit
class TestAnExistingFileKeepsItsMode:
    """Rewriting a document is no occasion to change its permissions."""

    def test_a_world_readable_file_stays_world_readable(self, tmp_path: Path) -> None:
        """The regression: 0644 became 0600 on every regenerate."""
        target = tmp_path / "doc.json"
        target.write_text("{}")
        target.chmod(WORLD_READABLE)

        atomic_write_json(target, {"written": True})

        assert _mode(target) == WORLD_READABLE

    def test_a_restrictive_mode_is_also_preserved(self, tmp_path: Path) -> None:
        """Preserving means preserving, not forcing a default.

        A project that deliberately made a file group-only must not have
        it widened by a regenerate either.
        """
        target = tmp_path / "secret.txt"
        target.write_text("old")
        target.chmod(OWNER_ONLY)

        atomic_write_text(target, "new")

        assert _mode(target) == OWNER_ONLY

    def test_group_permissions_survive(self, tmp_path: Path) -> None:
        """0640 is the shape a shared build directory uses."""
        target = tmp_path / "shared.txt"
        target.write_text("old")
        target.chmod(GROUP_READABLE)

        atomic_write_text(target, "new")

        assert _mode(target) == GROUP_READABLE


@pytest.mark.unit
class TestANewFileFollowsTheUmask:
    """A generated file should look like any other the process writes."""

    def test_a_new_file_matches_what_open_would_have_produced(
        self, tmp_path: Path
    ) -> None:
        """0600 regardless of umask was the defect for new files.

        The umask is set and restored around the comparison because
        reading it requires setting it, and the test must not depend on
        whatever the runner happened to configure.
        """
        previous = os.umask(0o022)
        try:
            target = tmp_path / "fresh.txt"
            atomic_write_text(target, "content")

            assert _mode(target) == WORLD_READABLE
        finally:
            os.umask(previous)

    def test_a_stricter_umask_is_respected(self, tmp_path: Path) -> None:
        """Honouring the umask means honouring a restrictive one too."""
        previous = os.umask(0o077)
        try:
            target = tmp_path / "private.txt"
            atomic_write_text(target, "content")

            assert _mode(target) == OWNER_ONLY
        finally:
            os.umask(previous)


@pytest.mark.unit
class TestTheWriteIsStillAtomic:
    """The control: the mode fix must not break what this module is for."""

    def test_the_content_is_written(self, tmp_path: Path) -> None:
        """A chmod placed wrongly could leave the temporary behind."""
        target = tmp_path / "doc.txt"

        atomic_write_text(target, "payload")

        assert target.read_text() == "payload"
        assert not list(tmp_path.glob(".*.tmp")), "temporary left behind"
