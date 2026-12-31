"""MIRI changelog command — machine-readable change feed (MIRI-CLI-029).

The release history and the `--since` filter live in
the meta feature's `service/changelog.py`; this command renders what it returns.
"""

from __future__ import annotations

from typing import Final

import click

from miri_framework.cli.context import MIRIContext
from miri_framework.cli.output import emit_success, json_output_option

from ....core.service import ServiceError
from ....core.service_bridge import report_service_error
from ..service.changelog import changelog as release_changes

COMMAND_NAME: Final[str] = "changelog"


@click.command(COMMAND_NAME)
@click.option(
    "--since",
    "since_version",
    default=None,
    help="Only releases after this version (e.g. --since 0.1.0).",
)
@json_output_option
@click.pass_context
def changelog(ctx: click.Context, since_version: str | None) -> bool:
    """📜 Machine-readable release changes (query with --since).

    Lists what each release added, changed, deprecated, and removed —
    including CLI surfaces — so a returning agent can catch up without
    parsing prose.

    \b
    Examples:
        miri changelog --since 0.1.0 --json
        miri changelog
    """
    miri_ctx = MIRIContext.of(ctx)

    try:
        payload = release_changes(since_version)
    except ServiceError as error:
        report_service_error(miri_ctx, error, COMMAND_NAME)
    releases = payload.releases

    if miri_ctx.json_output:
        emit_success(payload)
        return True

    if not releases:
        click.echo("No releases after the given version.")
        return True
    for release in releases:
        click.echo(f"== {release.version} ==")
        for label, entries in (
            ("added", release.added),
            ("changed", release.changed),
            ("removed", release.removed),
        ):
            for entry in entries:
                click.echo(f"  {label}: {entry}")
        for deprecation in release.deprecations():
            click.echo(f"  deprecated: {deprecation.describe()}")
    return True
