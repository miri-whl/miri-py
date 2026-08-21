"""MIRI changelog command — machine-readable change feed (MIRI-CLI-029).

The release data below is the changelog's source of truth: typed entries a
returning agent can query with `--since`, in the shape MIRI-CLI-029 settled
(releases as an array of objects; deprecations as structured surfaces with
removal targets and replacements).
"""

from __future__ import annotations

import click
from packaging.version import InvalidVersion, Version
from pydantic import BaseModel, ConfigDict, Field

from ..output import emit_success, json_output_option


class DeprecatedSurface(BaseModel):
    """One deprecated surface: what, when it goes, what replaces it."""

    model_config = ConfigDict(frozen=True)

    surface: str = Field(default="")
    removed_in: str | None = Field(default=None)
    replacement: str = Field(default="")


class Release(BaseModel):
    """One release's machine-readable changes."""

    model_config = ConfigDict(frozen=True)

    version: str = Field(default="")
    added: list[str] = Field(default_factory=list)
    changed: list[str] = Field(default_factory=list)
    deprecated: list[DeprecatedSurface] = Field(default_factory=list)
    removed: list[str] = Field(default_factory=list)


class ChangelogPayload(BaseModel):
    """Machine payload for `miri changelog`."""

    model_config = ConfigDict(frozen=True)

    command: str = Field(default="changelog")
    releases: list[Release] = Field(default_factory=list)


# The authoritative release history, newest last. Surfaces named here are
# CLI commands/flags; schema bumps and exit-code changes belong here too.
RELEASES: tuple[Release, ...] = (
    Release(
        version="0.1.0",
        added=["init", "validate", "lint", "generate", "check", "build", "serve"],
    ),
    Release(
        version="0.2.0",
        added=[
            "score",
            "analyze-code",
            "doctor",
            "version",
            "upgrade-metadata",
            "check-update",
            "changelog",
            "--describe",
            "--json (root and per-command)",
            "score --execute confirmation gate (--yes to skip)",
        ],
        changed=[
            "--version prints a single parseable line",
            "JSON payloads carry schema_version and ok; failures emit "
            "structured error envelopes with stable error.code values",
            "lint-report-v1: flattened scores (conformance/health numbers, "
            "grade, profile), outcome ids and pass/fail statuses",
        ],
        deprecated=[
            DeprecatedSurface(
                surface="lint",
                removed_in=None,
                replacement="score",
            ),
        ],
        removed=[
            "serve (never implemented)",
            "compare-agents (was an advertised stub)",
            "quality-report (was an advertised stub)",
        ],
    ),
)


@click.command("changelog")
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

    Examples:
        miri changelog --since 0.1.0 --json
        miri changelog
    """
    miri_ctx = ctx.obj

    releases = list(RELEASES)
    if since_version is not None:
        try:
            threshold = Version(since_version)
            releases = [r for r in releases if Version(r.version) > threshold]
        except InvalidVersion:
            releases = [r for r in releases if r.version > since_version]

    payload = ChangelogPayload(releases=releases)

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
        for deprecation in release.deprecated:
            target = (
                f", removed in {deprecation.removed_in}"
                if deprecation.removed_in
                else ""
            )
            click.echo(
                f"  deprecated: {deprecation.surface} → "
                f"{deprecation.replacement}{target}"
            )
    return True
