"""MIRI changelog command — machine-readable change feed (MIRI-CLI-029).

The release data below is the changelog's source of truth: typed entries a
returning agent can query with `--since`, in the shape MIRI-CLI-029 settled
(releases as an array of objects; deprecations as structured surfaces with
removal targets and replacements).
"""

from __future__ import annotations

import click
from packaging.version import InvalidVersion, Version

from miri_framework.cli.distribution import ChangelogPayload, Release

from ..deprecations import deprecations_in
from ..main import MIRIContext
from ..output import emit_success, json_output_option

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
        # Sourced from the canonical record so a deprecation can never be
        # announced in --describe and missing here (MIRI-CLI-036).
        deprecated=list(deprecations_in("0.2.0")),
        removed=[
            "serve (never implemented)",
            "compare-agents (was an advertised stub)",
            "quality-report (was an advertised stub)",
        ],
    ),
    # From here the tool's version tracks the standard it implements:
    # this is 0.6.0 because it implements MIRI Standard 0.6.0. The jump
    # from 0.2.0 skips no releases — 0.3/0.4/0.5 were never published —
    # and the earlier numbers stay as they shipped.
    Release(
        version="0.6.0",
        added=[
            "conformance (run a standard check family against this CLI)",
            "consume (read an installed package as an agent would)",
            "trigger (answer one Agent Integration Contract event)",
            "mcp (serve metadata over MCP, stdio)",
            "build --attest (MIRI-CONFORMANCE.json bound to wheel contents)",
            "build --verify (end the build on a MUST failure)",
            "build --api-graph",
            "score --previous-release, --compare-to, --network",
            "score --format pdf",
        ],
        changed=[
            "the tool's version now tracks the standard's: 0.6.0 "
            "implements MIRI Standard 0.6.0",
            "checks are the committee's vendored definitions at a pinned "
            "commit, loaded through a rule engine rather than hardcoded",
            "three verdicts: conforming / non-conforming / undetermined, "
            "with the assessed denominator reported beside the percentage",
            # Named by behaviour, not by check id: an id in an expression
            # couples this module's spelling to the committee's vocabulary,
            # which the check-id audit holds at zero for src.
            "the examples-runnable check executes examples as __main__ "
            "with a clean argv; it previously passed on a clean import",
        ],
        deprecated=list(deprecations_in("0.6.0")),
    ),
    Release(
        version="0.7.0",
        changed=[
            "checks are vendored from the standard's released wheel, "
            "verified against its published sha256, rather than from a "
            "commit; the pin is read off the wheel's own manifest",
            "standard 0.7.0: migration-guide.json must report a measured "
            "delta rather than an all-zeros document",
            "scoring-v2 supersedes scoring-v1 — tier weight is "
            "renormalised over the tiers a check declares",
        ],
        deprecated=list(deprecations_in("0.7.0")),
        removed=[
            "lint (deprecated in 0.2.0, superseded by `score`) — the "
            "MIRILinter library it drove remains importable",
        ],
    ),
    Release(
        version="0.12.0",
        changed=[
            "--describe marks build destructive (it runs the project's "
            "build backend), and init --force and build --attest "
            "destructive (each overwrites files)",
            "--describe marks --output on score, analyze-code and "
            "validate, and mcp --log, as mutating; upgrade-metadata is "
            "no longer marked mutating, because it writes nothing",
            "doctor --verbose prints the traceback when diagnostics fail; "
            "it was accepted and ignored before",
        ],
        deprecated=list(deprecations_in("0.12.0")),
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
    miri_ctx = MIRIContext.of(ctx)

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
        for deprecation in release.deprecations():
            click.echo(f"  deprecated: {deprecation.describe()}")
    return True
