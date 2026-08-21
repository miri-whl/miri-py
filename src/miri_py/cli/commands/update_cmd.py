"""MIRI check-update command — release-manifest comparison (MIRI-CLI-025)."""

from __future__ import annotations

import json as _json
from enum import StrEnum
from typing import Final

import click
from packaging.version import InvalidVersion, Version
from pydantic import BaseModel, ConfigDict, Field

from ...core.version_manager import VersionManager
from ..describe import PYPI_JSON_URL
from ..output import ErrorCode, emit_error, emit_success, json_output_option

INSTALL_HINT: Final[str] = "pip install --upgrade miri-py"


class UpdateUrgency(StrEnum):
    """The standard's closed set of update urgencies (CLI Spec §5.1)."""

    NONE = "none"
    ROUTINE = "routine"
    RECOMMENDED = "recommended"
    SECURITY = "security"


class UpdatePayload(BaseModel):
    """Machine payload for `miri check-update` (CLI Spec §5.1 shape)."""

    model_config = ConfigDict(frozen=True)

    command: str = Field(default="check-update")
    current: str = Field(default="")
    latest: str = Field(default="")
    update_available: bool = Field(default=False)
    urgency: UpdateUrgency = Field(default=UpdateUrgency.NONE)
    manifest: str = Field(default=PYPI_JSON_URL)
    install_hint: str = Field(default=INSTALL_HINT)


@click.command("check-update")
@json_output_option
@click.pass_context
def check_update(ctx: click.Context) -> bool:
    """🔄 Check the release manifest for a newer miri-py version.

    Consults the PyPI JSON manifest (the same endpoint `--describe`
    declares under update_check) and compares against this binary's own
    version. Never auto-updates; diagnostics go to stderr.

    Examples:
        miri check-update
        miri check-update --json
    """
    from ...linter.checks.implementations.network import http_fetch

    miri_ctx = ctx.obj
    current = VersionManager.get_version()

    result = http_fetch(PYPI_JSON_URL)
    if result.status != 200:
        message = (
            f"release manifest unreachable ({PYPI_JSON_URL}, "
            f"HTTP {result.status or 'error'}) — offline, or miri-py is "
            "not yet published"
        )
        if miri_ctx.json_output:
            emit_error(ErrorCode.UPDATE_CHECK_UNAVAILABLE, message)
        click.echo(f"warning: {message}", err=True)
        ctx.exit(1)

    try:
        latest = str(_json.loads(result.body)["info"]["version"])
    except (ValueError, KeyError, TypeError):
        message = "release manifest returned an unparsable document"
        if miri_ctx.json_output:
            emit_error(ErrorCode.UPDATE_CHECK_UNAVAILABLE, message)
        click.echo(f"warning: {message}", err=True)
        ctx.exit(1)

    try:
        update_available = Version(latest) > Version(current)
    except InvalidVersion:
        update_available = latest != current

    payload = UpdatePayload(
        current=current,
        latest=latest,
        update_available=update_available,
        # No advisory correlation yet, so an available update is at most
        # routine; urgency never exceeds what the tool can actually verify.
        urgency=UpdateUrgency.ROUTINE if update_available else UpdateUrgency.NONE,
    )

    if miri_ctx.json_output:
        emit_success(payload)
    elif update_available:
        click.echo(
            f"miri-py {latest} is available (you have {current}): {INSTALL_HINT}"
        )
    else:
        click.echo(f"miri-py {current} is up to date")
    return True
