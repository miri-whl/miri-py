"""The confirmation a gated tool needs: a token from its plan tool (phase 0.12.0, M4).

An agent cannot write into a project, or run its code, on its own
initiative. A plan tool returns, beside the command's dry run, a
`confirm` token that binds the tool it is for, the arguments the plan was
made with, the plan itself (every file the run would touch, every example
it would execute) and a fingerprint of the contents of every file the run
reads (`fingerprint.py`). The plan names those files in `reads`, paths
relative to the project (MCP Conformance §6.2): a folder there stands for
every file under it. The gated tool prepares again from its own
arguments and runs only when the token matches all four and has not
lapsed. So a token cannot be used for other arguments, for a plan that
moved, or for a wheel or project whose files were edited after the plan,
and it is good for one run: a client that retries a call does not write
twice.

The token is signed with a key the server makes when it starts and keeps
in memory, so a restart lapses every token. Every refusal happens before
anything is written or run. The pattern is arghos's `confirm.py`, where
the bound quantity is a cost; here it is the blast radius.
"""

from __future__ import annotations

import base64
import binascii
import hashlib
import hmac
import json
import secrets
import threading
import time
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from enum import StrEnum
from pathlib import Path
from typing import Final

from pydantic import BaseModel, ConfigDict, Field, JsonValue, StrictStr

from miri_framework.cli.output import ErrorCode, build_success_envelope
from miri_framework.foreign import Foreign

from ..json_types import JsonObject
from ..service import ServiceError
from .fingerprint import fingerprint
from .workspace import Workspace

#: How long a plan's token stays good: long enough to read it and ask.
TOKEN_TTL: Final[timedelta] = timedelta(minutes=10)
KEY_BYTES: Final[int] = 32
TOKEN_SEPARATOR: Final[str] = "."

AGAIN: Final[str] = "call {plan_tool} with the same arguments for a fresh one"
ERROR_MISSING: Final[str] = (
    "{tool} needs the confirm token {plan_tool} returns; {again}"
)
ERROR_MALFORMED: Final[str] = "that is not a confirm token; {again}"
ERROR_FOREIGN: Final[str] = (
    "that token was not issued by this server (a restart lapses every token); "
    "{again}"
)
ERROR_OTHER_TOOL: Final[str] = "that token is for {other}, not {tool}; {again}"
ERROR_LAPSED: Final[str] = "that token has lapsed; {again}"
ERROR_OTHER_ARGUMENTS: Final[str] = "that token was issued for other arguments; {again}"
ERROR_PLAN_CHANGED: Final[str] = (
    "the project changed since the plan, so the run would no longer do what "
    "was confirmed; {again}"
)
ERROR_INPUTS_CHANGED: Final[str] = (
    "a file the run reads changed since the plan: the plan lists the same "
    "files, but their contents are not the ones that were confirmed; {again}"
)
ERROR_SPENT: Final[str] = "that token has already started a run; {again}"


class GatedTool(StrEnum):
    """A tool that writes into the project or runs its code."""

    INIT = "init"
    GENERATE = "generate"
    BUILD = "build"
    SCORE_EXECUTE = "score_execute"
    ANALYZE_CODE = "analyze_code"

    def plan_tool(self) -> str:
        """The plan tool that issues this tool's token.

        Returns:
            Its name.
        """
        return f"plan_{self.value}"


class Claims(Foreign):
    """What a token says it is good for, signed by the server that issued it.

    A token comes back from a client, so its body is read as a foreign
    document: only an object reads at all, and nothing in it is believed
    until the signature over it checks out.

    Attributes:
        tool: The gated tool it starts.
        arguments: The digest of the arguments the plan was made from.
        plan: The digest of the plan.
        inputs: The fingerprint of every file the run reads.
        expires: When it lapses, in seconds since the epoch.
    """

    tool: GatedTool | None = None
    arguments: StrictStr = ""
    plan: StrictStr = ""
    inputs: StrictStr = ""
    expires: float = 0

    def body(self) -> bytes:
        """The claims as the token carries them.

        Returns:
            Their JSON, keys sorted, encoded.
        """
        return json.dumps(self.model_dump(mode="json"), sort_keys=True).encode()


class Confirmation(BaseModel):
    """A token, when it lapses, and the files it is bound to.

    Attributes:
        confirm: Pass to the gated tool, unchanged, with the same arguments.
        confirm_expires_utc: When it stops being accepted.
        reads: What the run reads, relative to the project, in the order
            the run reads them; a folder stands for every file under it.
            The token is bound to their contents as they were when the
            plan was made, and is refused once one changes (MCP
            Conformance §6.2). Empty when the run reads nothing.
    """

    model_config = ConfigDict(frozen=True)

    confirm: str
    confirm_expires_utc: str
    reads: list[str] = Field(default_factory=list)


@dataclass(frozen=True)
class SignedClaims:
    """What a token carries, once its signature checks out.

    Attributes:
        claims: What the token says it is good for.
        signature: Its signature, which tells one token from another.
    """

    claims: Claims
    signature: str


def _encode(raw: bytes) -> str:
    """URL-safe base64 with no padding.

    Args:
        raw: The bytes.

    Returns:
        The text.
    """
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode()


def _decode(text: str) -> bytes:
    """The inverse of `_encode`.

    Args:
        text: The text.

    Returns:
        The bytes.
    """
    return base64.urlsafe_b64decode(text + "=" * (-len(text) % 4))


def digest(value: JsonValue) -> str:
    """A digest of a JSON value, the same however its objects are ordered.

    Args:
        value: The arguments, or a plan dumped as JSON.

    Returns:
        The SHA-256 of its canonical form.
    """
    canonical = json.dumps(value, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(canonical.encode()).hexdigest()


def _refusal(gated: GatedTool, template: str, **values: str) -> ServiceError:
    """A refused token, with the way forward.

    Args:
        gated: The gated tool being called.
        template: Which refusal.
        **values: Its blanks.

    Returns:
        The error to raise.
    """
    again = AGAIN.format(plan_tool=gated.plan_tool())
    return ServiceError(
        ErrorCode.CONFIRMATION_REQUIRED, template.format(again=again, **values)
    )


@dataclass(frozen=True)
class Confirmer:
    """Issues and checks plan tokens with one in-memory key, each good once.

    Attributes:
        key: The signing key, random per process.
    """

    key: bytes = field(default_factory=lambda: secrets.token_bytes(KEY_BYTES))
    # Internal state, not constructor arguments: a caller hands in a key
    # at most, never a ledger of spent tokens or a lock.
    _spent: set[str] = field(default_factory=set, init=False, repr=False)
    _lock: threading.Lock = field(
        default_factory=threading.Lock, init=False, repr=False
    )

    def _sign(self, body: bytes) -> str:
        """The body's signature.

        Args:
            body: The claims, encoded.

        Returns:
            The signature, encoded.
        """
        return _encode(hmac.new(self.key, body, hashlib.sha256).digest())

    def issue(
        self,
        tool: GatedTool,
        arguments: JsonValue,
        plan: JsonValue,
        inputs: str,
        reads: Sequence[str] = (),
    ) -> Confirmation:
        """A token for `tool` to carry out this plan with these arguments.

        Args:
            tool: The gated tool the token is for.
            arguments: What the plan was made from.
            plan: The plan, as JSON.
            inputs: The fingerprint of every file the run reads.
            reads: Those files, as the plan names them.

        Returns:
            The token, when it lapses, and what it is bound to.
        """
        expires = time.time() + TOKEN_TTL.total_seconds()
        body = Claims(
            tool=tool,
            arguments=digest(arguments),
            plan=digest(plan),
            inputs=inputs,
            expires=expires,
        ).body()
        return Confirmation(
            confirm=f"{_encode(body)}{TOKEN_SEPARATOR}{self._sign(body)}",
            confirm_expires_utc=datetime.fromtimestamp(expires, UTC).isoformat(),
            reads=list(reads),
        )

    def _signed_claims(self, token: str, tool: GatedTool) -> SignedClaims:
        """The claims a token carries, once its signature checks out.

        Args:
            token: What the caller passed as `confirm`.
            tool: The gated tool being called.

        Returns:
            The claims, with the signature that identifies the token.

        Raises:
            ServiceError: CONFIRMATION_REQUIRED when this server did not
                issue the token.
        """
        try:
            encoded, signature = token.split(TOKEN_SEPARATOR)
            body = _decode(encoded)
            claims = Claims.read(json.loads(body))
        except (ValueError, binascii.Error) as error:
            raise _refusal(tool, ERROR_MALFORMED) from error
        if claims is None:
            raise _refusal(tool, ERROR_MALFORMED)
        if not hmac.compare_digest(signature, self._sign(body)):
            raise _refusal(tool, ERROR_FOREIGN)
        return SignedClaims(claims, signature)

    def check(
        self,
        token: str,
        tool: GatedTool,
        arguments: JsonValue,
        plan: JsonValue,
        inputs: str,
    ) -> None:
        """Accept a token for exactly this run, once, or refuse it.

        Args:
            token: What the caller passed as `confirm`.
            tool: The gated tool being called.
            arguments: What it was called with.
            plan: What it would do now, prepared again from those arguments.
            inputs: The fingerprint of every file the run reads, taken now.

        Raises:
            ServiceError: CONFIRMATION_REQUIRED naming what is wrong and the
                plan tool that gives a fresh token.
        """
        if not token:
            raise _refusal(
                tool, ERROR_MISSING, tool=tool.value, plan_tool=tool.plan_tool()
            )
        signed = self._signed_claims(token, tool)
        claims, signature = signed.claims, signed.signature
        if claims.tool is not tool:
            raise _refusal(
                tool, ERROR_OTHER_TOOL, other=str(claims.tool), tool=tool.value
            )
        if time.time() > claims.expires:
            raise _refusal(tool, ERROR_LAPSED)
        # Before the plan comparison: a run that used this token changed the
        # project, so a retry would otherwise be told the plan moved, which
        # hides the real reason.
        with self._lock:
            if signature in self._spent:
                raise _refusal(tool, ERROR_SPENT)
        if claims.arguments != digest(arguments):
            raise _refusal(tool, ERROR_OTHER_ARGUMENTS)
        if claims.plan != digest(plan):
            raise _refusal(tool, ERROR_PLAN_CHANGED)
        if claims.inputs != inputs:
            raise _refusal(tool, ERROR_INPUTS_CHANGED)
        with self._lock:
            if signature in self._spent:
                raise _refusal(tool, ERROR_SPENT)
            self._spent.add(signature)


#: The server's confirmer: one key for the life of the process.
CONFIRMER: Final[Confirmer] = Confirmer()


def confirmable(
    tool: GatedTool,
    arguments: BaseModel,
    payload: BaseModel,
    inputs: Iterable[Path],
    workspace: Workspace,
) -> JsonObject:
    """The command's dry-run document, with the token for its gated tool.

    Args:
        tool: The gated tool the token is for.
        arguments: What the plan was made from.
        payload: The dry run.
        inputs: Every file and folder the run reads, each inside the
            project.
        workspace: The project, which `reads` is relative to.

    Returns:
        The document, with `confirm`, `confirm_expires_utc` and `reads`
        beside it.
    """
    read = tuple(inputs)
    confirmation = CONFIRMER.issue(
        tool,
        arguments.model_dump(mode="json"),
        payload.model_dump(mode="json"),
        fingerprint(read),
        reads=workspace.relative(read),
    )
    return {**build_success_envelope(payload), **confirmation.model_dump()}


def confirmed(
    confirm: str,
    tool: GatedTool,
    arguments: BaseModel,
    plan: BaseModel,
    inputs: Iterable[Path],
) -> None:
    """Accept the token for this run, or refuse before anything happens.

    Args:
        confirm: The token.
        tool: The gated tool being called.
        arguments: What it was called with.
        plan: What it would do now.
        inputs: Every file and folder the run reads.
    """
    CONFIRMER.check(
        confirm,
        tool,
        arguments.model_dump(mode="json"),
        plan.model_dump(mode="json"),
        fingerprint(inputs),
    )
