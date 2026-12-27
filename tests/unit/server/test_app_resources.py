"""Resources and prompts as a client sees them, through the SDK's in-process client (M7)."""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import pytest

pytest.importorskip("mcp")

from mcp import Client  # noqa: E402
from mcp.shared.exceptions import MCPError  # noqa: E402

from miri_py.app.mcp.prompts import PROMPTS  # noqa: E402
from miri_py.app.mcp.resources import RESOURCES, URI_LAST_SCORE  # noqa: E402
from miri_py.core.json_types import JsonObject  # noqa: E402
from miri_py.core.mcp.background import LiveRun  # noqa: E402
from miri_py.core.mcp.confirm import GatedTool  # noqa: E402
from miri_py.core.mcp.reports import LastReport  # noqa: E402
from miri_py.features.score import mcp as score_tools  # noqa: E402
from tests.support.mcp_client import (  # noqa: E402
    recorded_score_report,
    with_client,
)

WHEEL = "dist/sample_pkg-1.0.0-py3-none-any.whl"
#: A whole report: the client checks a result against its output schema.
REPORT: JsonObject = recorded_score_report()


@dataclass
class StandInReport:
    """What `score_wheel`'s report gives a tool: its document.

    Attributes:
        document: The lint-report-v1 document it stands for.
    """

    document: JsonObject = field(default_factory=lambda: dict(REPORT))

    def as_document(self) -> JsonObject:
        """The document.

        Returns:
            The stand-in document.
        """
        return self.document


@dataclass
class StandInRun:
    """What `score_wheel` returns, without opening a wheel.

    Attributes:
        report: The report.
        prior_report_warning: No warning.
    """

    report: StandInReport = field(default_factory=StandInReport)
    prior_report_warning: str | None = None


def _stand_in_score(**_: Any) -> StandInRun:
    """Score nothing, quickly.

    Returns:
        A run carrying the stand-in report.
    """
    return StandInRun()


@pytest.fixture
def served(tmp_path: Path) -> Path:
    """A project with a wheel file the score tool's path check accepts.

    Args:
        tmp_path: pytest's per-test folder.

    Returns:
        The project.
    """
    wheel = tmp_path / WHEEL
    wheel.parent.mkdir(parents=True)
    wheel.write_bytes(b"")
    return tmp_path


@pytest.mark.unit
class TestListing:
    """The tables and the listings agree."""

    def test_resources_and_templates(self, tmp_path: Path) -> None:
        """Fixed URIs as resources, `{name}` URIs as templates."""

        async def act(client: Client) -> tuple[set[str], set[str]]:
            fixed = await client.list_resources()
            templates = await client.list_resource_templates()
            return (
                {str(resource.uri) for resource in fixed.resources},
                {template.uri_template for template in templates.resource_templates},
            )

        fixed, templates = with_client(tmp_path, act)
        assert fixed == {spec.uri for spec in RESOURCES if not spec.templated}
        assert templates == {spec.uri for spec in RESOURCES if spec.templated}

    def test_prompts_carry_their_summary_and_argument(self, tmp_path: Path) -> None:
        """The description stops before Args; the wheel is optional."""

        async def act(client: Client) -> list[Any]:
            return list((await client.list_prompts()).prompts)

        listed = {prompt.name: prompt for prompt in with_client(tmp_path, act)}
        assert set(listed) == {prompt.name for prompt in PROMPTS}
        for prompt in listed.values():
            assert prompt.description
            assert "Args:" not in prompt.description
            assert [(arg.name, arg.required) for arg in prompt.arguments] == [
                ("wheel", False)
            ]


@pytest.mark.unit
class TestReading:
    """A read answers the text, or the protocol's error."""

    def test_nothing_scored_is_an_error_naming_score(self, tmp_path: Path) -> None:
        """The client is told what to call first."""

        async def act(client: Client) -> MCPError | None:
            try:
                await client.read_resource(URI_LAST_SCORE)
            except MCPError as error:
                return error
            return None

        error = with_client(tmp_path, act)
        assert error is not None
        assert "call score" in error.message

    def test_a_score_is_readable_after_it(
        self, served: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """The report the tool returned, at a URI, with no path given."""
        monkeypatch.setattr(score_tools, "score_wheel", _stand_in_score)

        async def act(client: Client) -> tuple[Any, Any]:
            returned = await client.call_tool("score", {"wheel": WHEEL})
            kept = await client.read_resource(URI_LAST_SCORE)
            return returned.structured_content, kept.contents[0]

        returned, kept = with_client(served, act)
        assert returned == REPORT
        assert json.loads(kept.text) == REPORT
        assert kept.mime_type == "application/json"

    def test_a_prompt_renders_with_the_wheel(self, tmp_path: Path) -> None:
        """The client gets one user message naming the wheel and the tools."""

        async def act(client: Client) -> Any:
            return await client.get_prompt("fix_first_must_failure", {"wheel": WHEEL})

        result = with_client(tmp_path, act)
        [message] = result.messages
        assert message.role == "user"
        assert WHEEL in message.content.text
        assert "`score`" in message.content.text


@pytest.mark.unit
class TestTheExecutingScoreKeepsItsReport:
    """A background score_execute run leaves its report where score leaves one."""

    def test_the_run_keeps_its_report(
        self, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
    ) -> None:
        """Once the run ends, the resource serves what it produced."""
        monkeypatch.setattr(score_tools, "score_wheel", _stand_in_score)
        reports = LastReport()
        live = LiveRun(
            run="score_execute-test", tool=GatedTool.SCORE_EXECUTE, command="score"
        )
        document = score_tools._run_score_execute({}, live, reports)  # type: ignore[arg-type]
        assert reports.latest() == document == REPORT
