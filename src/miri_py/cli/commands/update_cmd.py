"""MIRI check-update command — release-manifest comparison (MIRI-CLI-025).

The comparison lives in `miri_py.service.update`; this command prints its
warnings on stderr and renders the answer.
"""

from __future__ import annotations

import click

from ...service.update import PACKAGE_NAME, install_hint
from ...service.update import check_update as compare_with_manifest
from ..main import MIRIContext
from ..output import emit_success, json_output_option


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
    miri_ctx = MIRIContext.of(ctx)
    check = compare_with_manifest()
    payload = check.payload
    for warning in check.warnings:
        click.echo(f"warning: {warning}", err=True)

    if miri_ctx.json_output:
        emit_success(payload)
        return True

    current = payload.current
    latest = payload.latest
    if payload.update_available is None:
        click.echo(
            f"{PACKAGE_NAME} {current} — update status unknown (manifest unreachable)"
        )
    elif payload.advisories:
        click.echo(
            f"SECURITY: {PACKAGE_NAME} {current} is covered by "
            f"{', '.join(payload.advisories)} — {install_hint(latest)}"
        )
    elif payload.update_available:
        click.echo(
            f"{PACKAGE_NAME} {latest} is available (you have {current}): {install_hint(latest)}"
        )
    else:
        click.echo(f"{PACKAGE_NAME} {current} is up to date")
    return True
