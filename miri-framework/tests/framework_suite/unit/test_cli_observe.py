"""The judge watches an invocation: stdin closed, an empty folder, the network trapped.

J4's rules run a subject's commands bare and ask what they did: whether
one waited for input (MIRI-CLI-006), phoned home (026), or reached out while
declaring `open_world: false` (041). These tests pin the plumbing those
rules stand on, with small programs written for the purpose.
"""

from __future__ import annotations

import json
import sys
import urllib.error
import urllib.request
from pathlib import Path

import pytest

from miri_framework.operators.cli_subject import (
    CliSubject,
    CommandSelector,
    DescribedCommand,
    read_describe,
)
from miri_framework.operators.cli_trap import (
    BYPASS_VARIABLES,
    PROXY_VARIABLES,
    UNREADABLE_REQUEST,
    NetworkTrap,
    requested_host,
)

PHONES_HOME = """
import urllib.request
try:
    urllib.request.urlopen("http://updates.example.invalid/latest", timeout=5)
except Exception:
    pass
print("done")
"""
SHOWS_ITS_FOLDER = """
import os
print(os.getcwd())
print(len(os.listdir(".")))
"""
WAITS = """
import time
time.sleep(30)
"""


def program(tmp_path: Path, name: str, source: str) -> tuple[str, ...]:
    """A subject that is a small Python script.

    Args:
        tmp_path: Where to write it.
        name: Its file name.
        source: Its code.

    Returns:
        The argv that starts it.
    """
    script = tmp_path / name
    script.write_text(source, encoding="utf-8")
    return (sys.executable, str(script))


@pytest.mark.unit
class TestTheTrap:
    """A loopback proxy that records each connection and refuses it."""

    @pytest.mark.parametrize(
        ("line", "host"),
        [
            ("CONNECT api.github.com:443 HTTP/1.1", "api.github.com:443"),
            ("GET http://example.com/x HTTP/1.1", "example.com"),
            ("GET /x HTTP/1.1", "GET /x HTTP/1.1"),
            ("", UNREADABLE_REQUEST),
        ],
    )
    def test_it_reads_the_host_asked_for(self, line: str, host: str) -> None:
        """CONNECT names host and port; an absolute URL names its host."""
        assert requested_host(line) == host

    def test_it_records_and_refuses(self) -> None:
        """A client that honours the proxy reaches the trap and is told no."""
        with NetworkTrap() as trap:
            opener = urllib.request.build_opener(
                urllib.request.ProxyHandler({"http": trap.url})
            )
            with pytest.raises(urllib.error.HTTPError) as refused:
                opener.open("http://example.invalid/feed", timeout=5)
            reaches = trap.reaches()

        assert refused.value.code == 403
        assert reaches == ("example.invalid",)

    def test_its_environment_leaves_no_way_round(self) -> None:
        """Every proxy variable points at it, and the bypass list is gone."""
        with NetworkTrap() as trap:
            environment = trap.env({"NO_PROXY": "*", "no_proxy": "*", "HOME": "/h"})

            assert all(environment[name] == trap.url for name in PROXY_VARIABLES)
            assert not set(BYPASS_VARIABLES) & environment.keys()
            assert environment["HOME"] == "/h"


@pytest.mark.unit
class TestAnObservedRun:
    """What a bare invocation did, and where."""

    def test_a_request_reaches_the_trap(self, tmp_path: Path) -> None:
        """The host the program asked for is recorded; it still finishes."""
        observed = CliSubject(program(tmp_path, "home.py", PHONES_HOME)).observe([])

        assert observed.ran is not None
        assert observed.ran.stdout.strip() == "done"
        assert observed.reaches == ("updates.example.invalid",)

    def test_it_starts_in_an_empty_folder(self, tmp_path: Path) -> None:
        """Not the judge's folder, and nothing in it."""
        observed = CliSubject(program(tmp_path, "where.py", SHOWS_ITS_FOLDER)).observe(
            []
        )

        assert observed.ran is not None
        folder, count = observed.ran.stdout.split()
        assert Path(folder).resolve() != Path.cwd().resolve()
        assert count == "0"

    def test_a_relative_program_still_starts(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """`./tool` names a file in the judge's folder, wherever the run starts."""
        program(tmp_path, "where.py", SHOWS_ITS_FOLDER)
        monkeypatch.chdir(tmp_path)

        observed = CliSubject((sys.executable, "./where.py")).observe([])

        assert observed.ran is not None
        assert observed.ran.returncode == 0

    def test_one_that_does_not_finish_is_waiting(self, tmp_path: Path) -> None:
        """Past the deadline it counts as waiting for input, and says so."""
        observed = CliSubject(program(tmp_path, "wait.py", WAITS)).observe(
            [], timeout=0.5
        )

        assert observed.timed_out
        assert observed.ran is None
        assert "stdin closed" in observed.problem


@pytest.mark.unit
class TestDeclaredSafe:
    """A command runs bare only when its entry says false to all four."""

    FOUR = {"mutating": False, "destructive": False, "open_world": False}

    @pytest.mark.parametrize(
        ("entry", "safe"),
        [
            ({**FOUR, "uses_model": False}, True),
            (FOUR, False),
            ({**FOUR, "uses_model": False, "mutating": True}, False),
            ({"open_world": False, "uses_model": False}, False),
            ({**FOUR, "uses_model": False, "open_world": True}, False),
        ],
        ids=["all-four", "no-uses_model", "mutating", "v1-marks-absent", "reaches"],
    )
    def test_only_an_explicit_false_on_all_four(self, entry: dict, safe: bool) -> None:
        """An absent field is a question nobody answered."""
        command = DescribedCommand.model_validate({"name": "x", **entry})

        assert command.declared_safe() is safe
        assert CommandSelector(safe=True).admits(command) is safe

    def test_said_names_it(self) -> None:
        """A rule that found no safe command says what it looked for."""
        assert "declared safe" in CommandSelector(safe=True).said()


@pytest.mark.unit
class TestDescribeV2Codes:
    """A describe-v2 document lists each command's codes; v1 does not."""

    def document(self, schema_version: str) -> str:
        """A describe document with codes on two commands.

        Args:
            schema_version: "1" or "2".

        Returns:
            The JSON.
        """
        return json.dumps(
            {
                "schema_version": schema_version,
                "commands": [
                    {"name": "a", "error_codes": ["VALIDATION", "STALE_INDEX"]},
                    {
                        "name": "b",
                        "error_codes": [
                            {"code": "INDEX_LOCKED", "refines": "TRANSIENT"},
                            "STALE_INDEX",
                        ],
                    },
                ],
            }
        )

    def test_v2_codes_are_the_tools_own(self) -> None:
        """Bare strings and objects, each once, the standard's five left out."""
        reading = read_describe(self.document("2"))

        assert reading.error_codes() == ["STALE_INDEX", "INDEX_LOCKED"]

    def test_v1_lists_none(self) -> None:
        """A v1 document has no field for them; the file supplies them."""
        assert read_describe(self.document("1")).error_codes() == []
