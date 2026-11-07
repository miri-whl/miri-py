"""MIRI check-update command — release-manifest comparison (MIRI-CLI-025)."""

from __future__ import annotations

from typing import Final

import click
from packaging.version import InvalidVersion, Version

from miri_framework.cli.distribution import (
    OsvResponse,
    PyPIRelease,
    UpdatePayload,
    UpdateUrgency,
)
from miri_framework.config import current as _framework_config

from ...core.version_manager import VersionManager
from ..describe import PYPI_JSON_URL
from ..main import MIRIContext
from ..output import emit_success, json_output_option

#: The product identity, from the same configuration the engine boots.
PACKAGE_NAME: Final[str] = _framework_config().product_distribution
#: How to upgrade, on the machine channel an agent reads.
#:
#: This said `pip install --upgrade {PACKAGE_NAME}`, which named a
#: distribution that is not on PyPI and whose name is UNREGISTERED
#: there, so the command failed as written and would install whatever
#: a stranger registered under it. It is the worst of the six places
#: this happened, because `check-update --json` is read by agents and
#: `install_hint` is a field designed to be acted on.
#:
#: `tests/unit/test_install_hints.py` scans shipped files for this, and
#: it did not catch this one: the offending string was composed from a
#: constant rather than written out, so a static scan could not see it.
#: That test now asserts this value directly as well.
#: The repository the hint installs from.
SOURCE_REPOSITORY: Final[str] = "https://github.com/miri-whl/miri-py.git"


def install_hint(latest: str = "") -> str:
    """How to install a given version, for a caller to act on.

    Named by TAG, not by branch. This pointed at `@main` after 0.8.4
    moved it off the unregistered PyPI name, and a moving branch is the
    wrong target for a field an agent acts on with no human reading: it
    installs whatever happened to land there, which is neither the
    version `latest` reports nor any version that was released
    (reported against 0.8.5).

    Args:
        latest: The version the release manifest reports, when it could
            be read. Empty when the manifest was unreachable.

    Returns:
        An install command naming a release tag, or the releases page
        where no version is known, rather than a guess.
    """
    if not latest:
        return f"see {SOURCE_REPOSITORY.removesuffix('.git')}/releases"
    return f'uv tool install --python 3.13 "git+{SOURCE_REPOSITORY}@v{latest}"'


def _covering_advisories(version: str) -> tuple[list[str], str]:
    """Advisory identifiers covering the running version (MIRI-CLI-028).

    Queries only the sources `--describe` declares AUTHORITATIVE for this
    artifact — a non-authoritative source covers the dependency tree, and
    treating its records as covering the tool itself would raise urgency
    on someone else's vulnerability.

    An unreachable source yields no identifiers and a reason: absence of
    an answer is never evidence of absence of an advisory, so the caller
    warns rather than reporting a clean bill.

    Args:
        version: The running version to join against.

    Returns:
        (identifiers, reason) — reason is empty when a source answered.
    """
    from ...linter.checks.implementations.network import http_fetch
    from ..describe import DescribeDocument

    document = DescribeDocument()
    sources = document.authoritative_sources()
    if not sources:
        return [], "no advisory source is declared authoritative for this artifact"

    identifiers: list[str] = []
    unreachable: list[str] = []
    for source in sources:
        result = http_fetch(
            source.url,
            json_body={
                "package": {"name": PACKAGE_NAME, "ecosystem": source.ecosystem},
                "version": version,
            },
        )
        if not result.ok():
            unreachable.append(source.url)
            continue
        response = OsvResponse.of(result.body)
        if response is None:
            unreachable.append(source.url)
            continue
        identifiers.extend(response.identifiers())

    if unreachable and not identifiers:
        return [], f"advisory source unreachable ({', '.join(unreachable)})"
    return sorted(set(identifiers)), ""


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

    miri_ctx = MIRIContext.of(ctx)
    current = VersionManager.get_version()

    # An unreachable or unparsable manifest is the tri-state "unknown"
    # (MIRI-CLI-027): update_available null, exit 0 — being offline is a
    # successful answer, never an error envelope.
    latest = ""
    unknown_reason = ""
    result = http_fetch(PYPI_JSON_URL)
    if not result.ok():
        unknown_reason = (
            f"release manifest unreachable ({PYPI_JSON_URL}, "
            f"HTTP {result.status or 'error'}) — offline, or {PACKAGE_NAME} is "
            "not yet published"
        )
    else:
        latest = PyPIRelease.version_in(result.body)
        if not latest:
            unknown_reason = "release manifest returned an unparsable document"

    if unknown_reason:
        payload = UpdatePayload(
            current=current,
            manifest=PYPI_JSON_URL,
            install_hint=install_hint(latest),
        )
        click.echo(f"warning: {unknown_reason}", err=True)
        if miri_ctx.json_output:
            emit_success(payload)
        else:
            click.echo(
                f"{PACKAGE_NAME} {current} — update status unknown (manifest unreachable)"
            )
        return True

    try:
        update_available = Version(latest) > Version(current)
    except InvalidVersion:
        update_available = latest != current

    # MIRI-CLI-028: urgency is computed by joining the running version
    # against the declared authoritative advisory sources. Fleet policy
    # gates on this field, so reporting `routine` while a record covers
    # the running version demotes a security release to one nobody
    # prioritises.
    advisories, advisory_reason = _covering_advisories(current)
    if advisories:
        urgency = UpdateUrgency.SECURITY
    elif update_available:
        urgency = UpdateUrgency.ROUTINE
    else:
        urgency = UpdateUrgency.NONE
    if advisory_reason:
        click.echo(f"warning: {advisory_reason}", err=True)

    payload = UpdatePayload(
        current=current,
        latest=latest,
        update_available=update_available,
        urgency=urgency,
        advisories=advisories,
        manifest=PYPI_JSON_URL,
        install_hint=install_hint(latest),
    )

    if miri_ctx.json_output:
        emit_success(payload)
    elif advisories:
        click.echo(
            f"SECURITY: {PACKAGE_NAME} {current} is covered by "
            f"{', '.join(advisories)} — {install_hint(latest)}"
        )
    elif update_available:
        click.echo(
            f"{PACKAGE_NAME} {latest} is available (you have {current}): {install_hint(latest)}"
        )
    else:
        click.echo(f"{PACKAGE_NAME} {current} is up to date")
    return True
