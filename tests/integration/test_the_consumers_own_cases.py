"""The consuming team's own 116 cases, run as they run them.

They sent this package because copying cases out of their reports kept
failing. A report tables what is BROKEN, so each round we captured the
defects and not the cases they had confirmed working, and three times
we then broke one of those: AB1, AB2 and AB5 in one release, AC1 to
AC3 in the next, AD2 and AD5 in the one after.

So this is their package, run unmodified, with their runner and their
oracle. `inspect.signature` on the real imported class decides every
case; nothing here asserts an expected answer of ours.

OPEN is the list of cases that do not pass yet, each with the issue
that owns it. The assertion is exact in both directions. A case that
starts failing is a regression and fails this test. A case that starts
PASSING also fails it, until its line is removed, because the whole
reason this file exists is that good news went unrecorded.
"""

from __future__ import annotations

import os
import re
import subprocess
import sys
import tarfile
from pathlib import Path
from typing import Final

import pytest

#: The package as they sent it, kept verbatim. Re-extracted per run so
#: a test can never mutate the thing it is measuring against.
ARCHIVE: Final[Path] = (
    Path(__file__).resolve().parents[1]
    / "fixtures/consumer-cases/miri-consumer-cases-0.10.7.tar.gz"
)

#: Cases that do not pass yet, and what owns each. Remove a line when
#: its fix lands; the test fails until you do.
OPEN: Final[dict[str, str]] = {
    # AD5 is a documented trade, not a defect waiting on a fix.
    # `try: from pydantic import NoSuchModel as Base` raises because
    # the MODULE is there and the NAME is not. Settling it needs
    # either importing pydantic, which §5 forbids this consumer, or
    # concluding the name is absent from a static read of an
    # installed package's source, which MIRI-CONSUMER-011 forbids
    # ("static analysis never refutes"). So both branches stay
    # possible and the base stays unplaced.
    "solo/ad5_try_external_name_missing/ad5_try_external_name_missing.Other": "AD5",
}

#: Their runner prints one of these per failing case, then a total.
_FAILURE: Final[re.Pattern[str]] = re.compile(r"^(?:WRONG|MISSING) (\S+?): ", re.M)
_TOTAL: Final[re.Pattern[str]] = re.compile(r"^(\d+) of (\d+) match", re.M)


@pytest.fixture(scope="module")
def cases(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """Their package, extracted fresh.

    Args:
        tmp_path_factory: For a session directory.

    Returns:
        The directory holding `run_cases.py`.

    Raises:
        FileNotFoundError: When the archive is missing.
    """
    if not ARCHIVE.is_file():
        raise FileNotFoundError(f"{ARCHIVE} is missing")
    root = tmp_path_factory.mktemp("consumer-cases")
    with tarfile.open(ARCHIVE) as archive:
        archive.extractall(root, filter="data")
    return root / "miri-consumer-cases"


@pytest.fixture(scope="module")
def result(cases: Path) -> str:
    """What their runner prints.

    Run with `-I`, as their README says: the cases are packages this
    process must not pick anything up from, and isolated mode keeps
    the current directory off `sys.path`.

    Args:
        cases: The extracted package.

    Returns:
        Its combined output.
    """
    environment = dict(os.environ)
    environment["MIRI_NO_SCAN_CACHE"] = "1"
    finished = subprocess.run(  # noqa: S603
        [sys.executable, "-I", str(cases / "run_cases.py")],
        capture_output=True,
        text=True,
        timeout=600,
        env=environment,
        cwd=str(cases),
        check=False,
    )
    return finished.stdout + finished.stderr


@pytest.mark.integration
@pytest.mark.slow
class TestTheirCasesHoldTheLine:
    """Their oracle, their cases, our regressions."""

    def test_the_runner_ran(self, result: str) -> None:
        """A harness that failed to start proves nothing.

        Args:
            result: The runner's output.
        """
        assert _TOTAL.search(result), f"no total in output:\n{result[-2000:]}"

    def test_no_case_outside_the_open_list_fails(self, result: str) -> None:
        """A case that starts failing is a regression.

        Three releases running, the thing we broke was a case they had
        already confirmed working.

        Args:
            result: The runner's output.
        """
        failing = set(_FAILURE.findall(result))

        assert not failing - set(OPEN), (
            "these pass in their package and fail here: "
            f"{sorted(failing - set(OPEN))}"
        )

    def test_every_open_case_is_still_open(self, result: str) -> None:
        """A case that starts passing has to be recorded as fixed.

        Strict on purpose. Absorbing good news without writing it down
        is the habit that cost three rounds, and a list that quietly
        over-states what is broken is the same defect pointing the
        other way.

        Args:
            result: The runner's output.
        """
        failing = set(_FAILURE.findall(result))
        fixed = {case: OPEN[case] for case in set(OPEN) - failing}

        assert not fixed, f"these now pass; remove them from OPEN: {fixed}"
