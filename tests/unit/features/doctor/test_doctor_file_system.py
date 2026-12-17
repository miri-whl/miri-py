"""`doctor`'s file-system probe reads permissions; it writes nothing.

The probe tested write access by writing and deleting a fixed
`.miri_test_write` in the caller's directory. Two runs at once raced on
that one name, and the loser reported a writable directory as unwritable
and failed the run: `miri doctor` and the conformance check that runs it
both flaked under a parallel test run. A diagnostic that an agent calls
as a read-only tool must also leave the directory as it found it.
"""

import os
from pathlib import Path

import pytest

from miri_framework.cli.doctor import CheckStatus, DiagnosticResult, Section
from miri_py.features.doctor.engine.probes import check_file_system

WRITE_CHECK = "current_dir_write"


def _write_check(result: DiagnosticResult) -> str:
    """The status the probe gave the write-permission check.

    Args:
        result: A run the probe recorded into.

    Returns:
        The write check's status.
    """
    return result.as_document()[Section.FILE_SYSTEM.value][WRITE_CHECK].status


class TestTheFileSystemProbe:
    """Write access is asked of the OS and leaves no trace."""

    def test_a_writable_directory_passes_and_stays_untouched(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """The probe passes and the directory holds what it held before.

        Args:
            tmp_path: An empty, writable directory to probe.
            monkeypatch: Moves the working directory there.
        """
        monkeypatch.chdir(tmp_path)
        result = DiagnosticResult()

        check_file_system(result)

        assert _write_check(result) == CheckStatus.PASS
        assert list(tmp_path.iterdir()) == []

    def test_an_unwritable_directory_fails_the_run(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """A directory the OS refuses writes to is reported and fails the run.

        Args:
            tmp_path: The directory to probe.
            monkeypatch: Moves there and makes the OS refuse writes.
        """
        monkeypatch.chdir(tmp_path)
        real_access = os.access
        monkeypatch.setattr(
            os,
            "access",
            lambda path, mode: mode != os.W_OK and real_access(path, mode),
        )
        result = DiagnosticResult()

        check_file_system(result)

        assert _write_check(result) == CheckStatus.FAIL
        assert result.is_healthy is False
