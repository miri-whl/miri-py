"""MIRI upgrade-metadata command - Upgrade MIRI metadata to latest version."""

from pathlib import Path

import click

from ...linter.checks import get_registry
from ..output import (
    ErrorCode,
    emit_error,
    expected_version_option,
    json_output_option,
)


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
    """⬆️ Upgrade MIRI metadata to latest version.

    Not implemented in this release. The command is advertised, so it
    answers — with a structured NOT_IMPLEMENTED and a non-zero exit,
    rather than printing a note and exiting 0.

    That distinction is the whole point of the surface right now: a
    caller who cannot tell "upgraded nothing because nothing needed
    upgrading" from "did not run" will act on the first reading. Three
    surfaces were removed in 0.2.0 for exactly this — advertised stubs
    that reported success — and this one keeps its name only until it is
    either implemented or retired.

    To regenerate metadata against the current schemas today, use
    `miri generate`, which rewrites every document from source.

    Examples:
        miri upgrade-metadata ./my-package
        miri upgrade-metadata ./pkg --target-version 0.3.0 --backup
    """
    target = target_version or get_registry().provenance.standard_version
    emit_error(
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
