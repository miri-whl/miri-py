"""A server that exits looks exactly like a server that crashed.

Reported as C6 by a coding agent. In a project whose virtualenv has no
miri, the plugin showed "failed to connect" and was then skipped for
fifteen minutes. The launcher knew the cause and printed it to stderr,
which a host does not show: for a server that failed to start there is
nowhere for stderr to go.

So the absence is served rather than signalled. The stub completes the
handshake, declares no tools, and puts the cause and the fix in
`instructions`, which is the field a host passes to its agent. The
agent then reads what to do instead of guessing.

Driven over real stdio, because the bug was entirely in which channel
the message went down.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

LAUNCHER: Path = Path(__file__).resolve().parents[2] / "plugins/miri/bin/miri_mcp.py"

HANDSHAKE: tuple[str, ...] = (
    '{"jsonrpc":"2.0","id":1,"method":"initialize",'
    '"params":{"protocolVersion":"2025-06-18"}}',
    '{"jsonrpc":"2.0","method":"notifications/initialized"}',
    '{"jsonrpc":"2.0","id":2,"method":"tools/list"}',
    '{"jsonrpc":"2.0","id":3,"method":"tools/call",'
    '"params":{"name":"miri_resolve"}}',
)


def _spoken(
    project: Path, path: str = "", server: str | None = None
) -> list[dict[str, object]]:
    """Every JSON-RPC reply the launcher sends for one project.

    `PATH` is emptied by default so the resolution cannot fall
    through to a miri installed elsewhere, which is the condition
    being tested. One test sets it on purpose.

    Args:
        project: A project directory with no miri in it.
        path: What to put on `PATH`, empty by default.
        server: The server's name, as `.mcp.json` passes it; None
            passes none, as the plugin did before there were two.

    Returns:
        The parsed replies, in order.
    """
    environment = dict(os.environ)
    environment["CLAUDE_PROJECT_DIR"] = str(project)
    environment["PATH"] = path
    finished = subprocess.run(  # noqa: S603
        [sys.executable, str(LAUNCHER), *([server] if server else [])],
        input="\n".join(HANDSHAKE) + "\n",
        capture_output=True,
        text=True,
        timeout=30,
        env=environment,
        check=False,
    )
    return [json.loads(line) for line in finished.stdout.splitlines() if line.strip()]


@pytest.mark.unit
class TestTheAbsenceIsServedNotSignalled:
    """Connect and explain, rather than exit and be guessed at."""

    def test_the_handshake_completes(self, tmp_path: Path) -> None:
        """A host that connects shows what the server says.

        Args:
            tmp_path: An empty project.
        """
        replies = _spoken(tmp_path)

        assert replies, "the launcher sent nothing; the host sees a crash"
        assert replies[0]["id"] == 1
        assert "result" in replies[0]

    def test_the_reason_and_the_fix_reach_the_agent(self, tmp_path: Path) -> None:
        """`instructions` is the channel; stderr was not.

        Args:
            tmp_path: An empty project.
        """
        result = _spoken(tmp_path)[0]["result"]
        assert isinstance(result, dict)
        instructions = result["instructions"]
        assert isinstance(instructions, str)

        assert "not installed in this project" in instructions
        assert "miri-py" in instructions

    def test_no_tools_are_claimed(self, tmp_path: Path) -> None:
        """Declaring a tool it cannot run would be worse than silence.

        Args:
            tmp_path: An empty project.
        """
        listed = next(reply for reply in _spoken(tmp_path) if reply["id"] == 2)
        result = listed["result"]
        assert isinstance(result, dict)

        assert result["tools"] == []

    def test_a_tool_call_answers_with_the_reason(self, tmp_path: Path) -> None:
        """A host may call anyway; the answer says why it cannot work.

        Args:
            tmp_path: An empty project.
        """
        called = next(reply for reply in _spoken(tmp_path) if reply["id"] == 3)
        result = called["result"]
        assert isinstance(result, dict)
        content = result["content"]
        assert isinstance(content, list)

        assert "not installed in this project" in str(content[0])

    def test_a_notification_is_not_answered(self, tmp_path: Path) -> None:
        """Replying to one is a protocol error, not a courtesy.

        Args:
            tmp_path: An empty project.
        """
        answered = {reply.get("id") for reply in _spoken(tmp_path)}

        assert answered == {1, 2, 3}


@pytest.mark.unit
class TestAProjectIsServedFromItsOwnEnvironment:
    """C10: the fallback answered about the wrong environment.

    A miri reports on the packages installed beside it. In a project
    whose virtualenv had no miri, the launcher ran one from `PATH`
    that lived in its own environment. That one connected, listed its
    own two packages, and answered PACKAGE_NOT_INSTALLED for an SDK
    sitting in this project's virtualenv, which is false here.

    Connecting to the wrong thing is worse than not connecting: the
    first answer is confidently wrong and the second says so.
    """

    def test_a_path_miri_is_declined_when_the_project_has_a_venv(
        self, tmp_path: Path
    ) -> None:
        """The absence is served even though a miri was found.

        Args:
            tmp_path: A project with a virtualenv and no miri in it.
        """
        (tmp_path / ".venv" / "bin").mkdir(parents=True)
        decoy = tmp_path / "elsewhere"
        decoy.mkdir()
        (decoy / "miri").write_text("#!/bin/sh\nexit 0\n", encoding="utf-8")
        (decoy / "miri").chmod(0o755)

        replies = _spoken(tmp_path, path=str(decoy))
        result = replies[0]["result"]
        assert isinstance(result, dict)

        assert "not installed in this project" in str(result["instructions"])

    def test_path_is_still_used_when_there_is_no_project_venv(
        self, tmp_path: Path
    ) -> None:
        """Nothing to be wrong about, so the fallback is fine.

        Args:
            tmp_path: A project with no virtualenv at all.
        """
        decoy = tmp_path / "elsewhere"
        decoy.mkdir()
        (decoy / "miri").write_text("#!/bin/sh\nexit 0\n", encoding="utf-8")
        (decoy / "miri").chmod(0o755)

        # The launcher execs the decoy, which exits 0 and says nothing,
        # so no JSON-RPC reply comes back. That is the fallback being
        # taken rather than refused.
        assert _spoken(tmp_path, path=str(decoy)) == []


#: A miri whose `serve --print-config --json` fails as one without the mcp
#: extra does, and which says nothing when asked to serve.
NO_EXTRA = """#!/bin/sh
if [ "$1" = "--json" ]; then
  echo '{"ok": false, "error": {"code": "VALIDATION", "legacy_code": "USAGE_ERROR", "message": "serve needs the mcp extra"}}'
  exit 2
fi
exit 0
"""
#: A miri whose probe succeeds, and which says nothing when asked to serve.
WITH_EXTRA = """#!/bin/sh
if [ "$1" = "--json" ]; then
  echo '{"ok": true}'
fi
exit 0
"""


def _miri(project: Path, script: str) -> None:
    """Put a stand-in miri in the project's virtualenv.

    Args:
        project: The project.
        script: The stand-in's shell script.
    """
    stand_in = project / ".venv" / "bin" / "miri"
    stand_in.parent.mkdir(parents=True)
    stand_in.write_text(script, encoding="utf-8")
    stand_in.chmod(0o755)


@pytest.mark.unit
class TestTheProducerIsProbedFirst:
    """`miri-producer` needs the mcp extra; without it the plugin still connects (K2).

    A plugin left on in every project starts this server in every
    project, and most never install the extra. A server that failed to
    connect in each of them would be the C6 report again, once per
    project.
    """

    def test_no_miri_is_explained(self, tmp_path: Path) -> None:
        """The producer's own reason, naming the extra.

        Args:
            tmp_path: An empty project.
        """
        result = _spoken(tmp_path, server="miri-producer")[0]["result"]
        assert isinstance(result, dict)
        instructions = str(result["instructions"])
        assert "miri-producer" in instructions
        assert "mcp extra" in instructions

    def test_a_miri_without_the_extra_is_explained_in_its_own_words(
        self, tmp_path: Path
    ) -> None:
        """What `miri serve` said is what the agent reads.

        Args:
            tmp_path: A project whose miri lacks the extra.
        """
        _miri(tmp_path, NO_EXTRA)
        replies = _spoken(tmp_path, server="miri-producer")
        result = replies[0]["result"]
        assert isinstance(result, dict)
        assert "serve needs the mcp extra" in str(result["instructions"])
        assert next(reply for reply in replies if reply["id"] == 2)["result"] == {
            "tools": []
        }

    def test_a_miri_with_the_extra_is_started(self, tmp_path: Path) -> None:
        """The probe passes, and the launcher becomes `miri serve`.

        The stand-in serves nothing, so no reply comes back: the absence
        was not served.

        Args:
            tmp_path: A project whose miri has the extra.
        """
        _miri(tmp_path, WITH_EXTRA)
        assert _spoken(tmp_path, server="miri-producer") == []

    def test_the_consumer_is_never_probed(self, tmp_path: Path) -> None:
        """`miri mcp` needs no extra; its start stays as it was.

        Args:
            tmp_path: A project whose miri lacks the extra.
        """
        _miri(tmp_path, NO_EXTRA)
        assert _spoken(tmp_path, server="miri-context") == []

    def test_an_unknown_server_is_refused(self, tmp_path: Path) -> None:
        """A plugin and launcher out of step say so, rather than serve the wrong thing.

        Args:
            tmp_path: An empty project.
        """
        finished = subprocess.run(  # noqa: S603
            [sys.executable, str(LAUNCHER), "miri-other"],
            input="",
            capture_output=True,
            text=True,
            timeout=30,
            env=dict(os.environ, CLAUDE_PROJECT_DIR=str(tmp_path)),
            check=False,
        )
        assert finished.returncode == 2
        assert "miri-producer" in finished.stderr
