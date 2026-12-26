"""MIRI upgrade-metadata command: a deprecated stub, removed in 0.14.0."""

from pathlib import Path

import click

from miri_framework.cli.output import (
    ErrorCode,
    MachineError,
    emit_error,
    expected_version_option,
    json_output_option,
)

from ....core.deprecations import deprecation_warning
from ...score import get_registry


@click.command("upgrade-metadata")
@click.argument("package_path", type=click.Path(exists=True, path_type=Path))
# No literal default: the standard's version lives in the vendored
# provenance, and a copy here goes stale the moment the checks are
# re-pinned. Resolved in the body so import stays cheap.
@click.option(
    "--target-version",
    default="",
    help="Target MIRI Standard version (default: the vendored checks' own)",
)
@click.option("--backup", is_flag=True, help="Create backup before upgrade")
@click.option(
    "--dry-run",
    is_flag=True,
    default=False,
    help="Report what would change without changing anything.",
)
@expected_version_option
@json_output_option
@click.pass_context
def upgrade_metadata(
    ctx: click.Context,
    package_path: Path,
    target_version: str,
    backup: bool,
    dry_run: bool,
    expected_version: str,
) -> None:
    """⬆️ [DEPRECATED] Upgrade MIRI metadata; use `miri generate`.

    Deprecated in 0.12.0 and removed in 0.14.0. No release ever
    implemented it. While it stays advertised it answers with a
    structured NOT_IMPLEMENTED and a non-zero exit rather than printing
    a note and exiting 0, because a caller who cannot tell "upgraded
    nothing because nothing needed it" from "did not run" acts on the
    first reading.

    `miri generate` rewrites every metadata document from source, which
    is what an upgrade would have done.

    Examples:
        miri generate ./my-package
    """
    click.echo(deprecation_warning("upgrade-metadata"), err=True)
    target = target_version or get_registry().provenance.standard_version
    emit_error(
        MachineError.for_code(
            ErrorCode.NOT_IMPLEMENTED,
            (
                f"upgrade-metadata cannot migrate {package_path} to "
                f"{target}: no migration is implemented in this release"
            ),
            command="upgrade-metadata",
            suggestions=[
                "run `miri generate` to rewrite every metadata document from source",
                "run `miri score` to see which checks the current metadata fails",
            ],
        )
    )
