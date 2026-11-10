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


def _spoken(project: Path) -> list[dict[str, object]]:
    """Every JSON-RPC reply the launcher sends for one project.

    `PATH` is emptied so the resolution cannot fall through to a miri
    installed elsewhere on the machine, which is the whole condition
    being tested.

    Args:
        project: A project directory with no miri in it.

    Returns:
        The parsed replies, in order.
    """
    environment = dict(os.environ)
    environment["CLAUDE_PROJECT_DIR"] = str(project)
    environment["PATH"] = ""
    finished = subprocess.run(  # noqa: S603
        [sys.executable, str(LAUNCHER)],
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
