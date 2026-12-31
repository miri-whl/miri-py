"""MIRI check-update command — release-manifest comparison (MIRI-CLI-025).

The comparison lives in the meta feature's `service/update.py`; this command prints its
warnings on stderr and renders the answer.
"""

from __future__ import annotations

from typing import Final

import click

from miri_framework.cli.context import MIRIContext
from miri_framework.cli.distribution import UpdateState
from miri_framework.cli.output import emit_success, json_output_option

from ..service.update import PACKAGE_NAME
from ..service.update import check_update as compare_with_manifest

# What a person reads for each answer. `payload.install_hint` is the
# hint the service built for the reported release.
STATE_LINES: Final[dict[UpdateState, str]] = {
    UpdateState.UNKNOWN: (
        "{product} {payload.current} — update status unknown (manifest unreachable)"
    ),
    UpdateState.SECURITY: (
        "SECURITY: {product} {payload.current} is covered by "
        "{advisories} — {payload.install_hint}"
    ),
    UpdateState.AVAILABLE: (
        "{product} {payload.latest} is available (you have {payload.current}): "
        "{payload.install_hint}"
    ),
    UpdateState.CURRENT: "{product} {payload.current} is up to date",
}


@click.command("check-update")
@json_output_option
@click.pass_context
def check_update(ctx: click.Context) -> bool:
    """🔄 Check the release manifest for a newer miri-py version.

    Consults the PyPI JSON manifest (the same endpoint `--describe`
    declares under update_check) and compares against this binary's own
    version. Never auto-updates; diagnostics go to stderr.

    \b
    Examples:
        miri check-update
        miri check-update --json
    """
    miri_ctx = MIRIContext.of(ctx)
    check = compare_with_manifest()
    payload = check.payload
    for warning in check.warnings:
        click.echo(f"warning: {warning}", err=True)

    if miri_ctx.json_output:
        emit_success(payload)
        return True

    line = STATE_LINES[payload.state()]
    click.echo(
        line.format(
            product=PACKAGE_NAME,
            payload=payload,
            advisories=", ".join(payload.advisories),
        )
    )
    return True
