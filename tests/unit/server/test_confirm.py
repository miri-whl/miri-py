"""A confirm token is good for one tool, one set of arguments, one plan, once.

Each refusal is a way an agent could otherwise write into a project or
run its code without the person having seen what it would do: no token,
one from another server or from before a restart, one that lapsed, one
for another tool or other arguments, one reused, one whose plan no
longer matches the project, and one whose files hold other contents
than the ones that were planned.
"""

from __future__ import annotations

import base64
import time

import pytest

from miri_framework.cli.output import ErrorCode
from miri_py.core.mcp.confirm import TOKEN_TTL, Confirmer, GatedTool, digest
from miri_py.core.service import ServiceError

ARGUMENTS = {"path": ".", "force": False}
PLAN = {"planned": [{"path": "/p/pyproject.toml", "action": "update"}]}
#: Stands for `fingerprint()` of the run's files at plan time.
INPUTS = "0" * 64


def _refusal(confirmer: Confirmer, token: str, **overrides: object) -> str:
    """Check a token and return why it was refused.

    Args:
        confirmer: The confirmer to check against.
        token: The token.
        **overrides: tool, arguments, plan or inputs to check with instead.

    Returns:
        The refusal's message.
    """
    tool = overrides.get("tool", GatedTool.INIT)
    arguments = overrides.get("arguments", ARGUMENTS)
    plan = overrides.get("plan", PLAN)
    inputs = overrides.get("inputs", INPUTS)
    with pytest.raises(ServiceError) as raised:
        confirmer.check(token, tool, arguments, plan, inputs)  # type: ignore[arg-type]
    assert raised.value.code is ErrorCode.CONFIRMATION_REQUIRED
    assert "plan_" in raised.value.message
    return raised.value.message


@pytest.fixture
def confirmer() -> Confirmer:
    """A confirmer with a key of its own.

    Returns:
        The confirmer.
    """
    return Confirmer()


def _token(confirmer: Confirmer) -> str:
    """A token for init with the test's arguments and plan.

    Args:
        confirmer: The issuer.

    Returns:
        The token.
    """
    return confirmer.issue(GatedTool.INIT, ARGUMENTS, PLAN, INPUTS).confirm


@pytest.mark.unit
class TestAGoodToken:
    """It is accepted once, for exactly what it was issued for."""

    def test_it_is_accepted(self, confirmer: Confirmer) -> None:
        """No exception means the run may start."""
        confirmer.check(_token(confirmer), GatedTool.INIT, ARGUMENTS, PLAN, INPUTS)

    def test_the_arguments_may_come_in_any_order(self, confirmer: Confirmer) -> None:
        """A client that serialises keys differently is not refused."""
        reordered = dict(reversed(list(ARGUMENTS.items())))
        confirmer.check(_token(confirmer), GatedTool.INIT, reordered, PLAN, INPUTS)

    def test_the_plan_tool_is_named_for_each_gated_tool(self) -> None:
        """A refusal tells the agent which tool to call again."""
        assert GatedTool.SCORE_EXECUTE.plan_tool() == "plan_score_execute"
        assert digest({"a": 1, "b": 2}) == digest({"b": 2, "a": 1})


@pytest.mark.unit
class TestEachRefusal:
    """Every refusal says why, and that the plan tool gives a fresh token."""

    def test_no_token(self, confirmer: Confirmer) -> None:
        """Calling the gated tool first is the commonest mistake."""
        assert "needs the confirm token" in _refusal(confirmer, "")

    def test_not_a_token(self, confirmer: Confirmer) -> None:
        """A string that does not parse is refused, not crashed on."""
        assert "not a confirm token" in _refusal(confirmer, "abc")
        assert "not a confirm token" in _refusal(confirmer, "a.b.c")

    @pytest.mark.parametrize("body", ["[]", "null", "3", '"init"', "{", ""])
    def test_a_body_that_is_not_an_object(
        self, confirmer: Confirmer, body: str
    ) -> None:
        """Only an object can hold claims, whatever signs it.

        Args:
            confirmer: The confirmer to check against.
            body: What the token carries in place of its claims.
        """
        encoded = base64.urlsafe_b64encode(body.encode()).rstrip(b"=").decode()
        assert "not a confirm token" in _refusal(confirmer, f"{encoded}.c2ln")

    def test_another_server_s_token(self, confirmer: Confirmer) -> None:
        """A token signed with another key, as after a restart."""
        foreign = _token(Confirmer())
        assert "not issued by this server" in _refusal(confirmer, foreign)

    def test_another_tool_s_token(self, confirmer: Confirmer) -> None:
        """A plan_init token does not open build."""
        message = _refusal(confirmer, _token(confirmer), tool=GatedTool.BUILD)
        assert "is for init, not build" in message

    def test_a_lapsed_token(
        self, confirmer: Confirmer, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """Ten minutes, then it is gone."""
        token = _token(confirmer)
        later = time.time() + TOKEN_TTL.total_seconds() + 1
        monkeypatch.setattr(time, "time", lambda: later)
        assert "lapsed" in _refusal(confirmer, token)

    def test_other_arguments(self, confirmer: Confirmer) -> None:
        """A token for a run without --force does not open one with it."""
        message = _refusal(
            confirmer, _token(confirmer), arguments={**ARGUMENTS, "force": True}
        )
        assert "other arguments" in message

    def test_a_changed_plan(self, confirmer: Confirmer) -> None:
        """The project moved between plan and run: the blast radius differs."""
        changed = {"planned": [{"path": "/p/pyproject.toml", "action": "create"}]}
        assert "changed since the plan" in _refusal(
            confirmer, _token(confirmer), plan=changed
        )

    def test_changed_contents_under_the_same_plan(self, confirmer: Confirmer) -> None:
        """A wheel rebuilt with other code lists the same files: refused."""
        message = _refusal(confirmer, _token(confirmer), inputs="1" * 64)
        assert "contents are not the ones that were confirmed" in message

    def test_a_reused_token(self, confirmer: Confirmer) -> None:
        """A client that retries does not write twice."""
        token = _token(confirmer)
        confirmer.check(token, GatedTool.INIT, ARGUMENTS, PLAN, INPUTS)
        assert "already started a run" in _refusal(confirmer, token)

    def test_a_tampered_token(self, confirmer: Confirmer) -> None:
        """Editing the claims breaks the signature."""
        body, signature = _token(confirmer).split(".")
        forged = f"{body[:-2]}xx.{signature}"
        message = _refusal(confirmer, forged)
        assert "not issued by this server" in message or "not a confirm" in message


@pytest.mark.unit
class TestWhatThePlanSaysItReads:
    """The token travels with the paths it is bound to (MCP Conformance §6.2)."""

    def test_the_confirmation_carries_the_reads(self, confirmer: Confirmer) -> None:
        """A linter reads them from the plan, not from the caller.

        Args:
            confirmer: A confirmer with its own key.
        """
        confirmation = confirmer.issue(
            GatedTool.INIT, ARGUMENTS, PLAN, INPUTS, reads=["proj", "dist/a.whl"]
        )
        assert confirmation.reads == ["proj", "dist/a.whl"]

    def test_a_run_that_reads_nothing_says_so(self, confirmer: Confirmer) -> None:
        """An empty list, never an absent one: the two mean different things.

        Args:
            confirmer: A confirmer with its own key.
        """
        dumped = confirmer.issue(GatedTool.INIT, ARGUMENTS, PLAN, INPUTS).model_dump()
        assert dumped["reads"] == []
