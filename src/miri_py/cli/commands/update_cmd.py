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
from ..main import MIRIContext
from ..output import emit_success, json_output_option

INSTALL_HINT: Final[str] = "pip install --upgrade miri-py"
PACKAGE_NAME: Final[str] = "miri-py"


class UpdateUrgency(StrEnum):
    """The standard's closed set of update urgencies (CLI Spec §5.1)."""

    NONE = "none"
    ROUTINE = "routine"
    RECOMMENDED = "recommended"
    SECURITY = "security"


class UpdatePayload(BaseModel):
    """Machine payload for `miri check-update` (CLI Spec §5.1 shape).

    Attributes:
        update_available: Tri-state per MIRI-CLI-027 — True/False when the
            manifest answered, None (wire ``null``) when it is unreachable:
            "not knowable right now" is a successful answer, not an error.
        advisories: Identifiers of advisory records covering the RUNNING
            version (MIRI-CLI-028). Empty when none cover it, and equally
            empty when no source could be reached — the two are
            distinguished by the stderr warning, never by inventing a
            verdict from silence.
    """

    model_config = ConfigDict(frozen=True)

    command: str = Field(default="check-update")
    current: str = Field(default="")
    latest: str = Field(default="")
    update_available: bool | None = Field(default=None)
    urgency: UpdateUrgency = Field(default=UpdateUrgency.NONE)
    advisories: list[str] = Field(default_factory=list)
    manifest: str = Field(default=PYPI_JSON_URL)
    install_hint: str = Field(default=INSTALL_HINT)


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
        if result.status != 200:
            unreachable.append(source.url)
            continue
        try:
            records = _json.loads(result.body).get("vulns") or []
        except (ValueError, AttributeError):
            unreachable.append(source.url)
            continue
        identifiers.extend(
            str(record["id"])
            for record in records
            if isinstance(record, dict) and record.get("id")
        )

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
    if result.status != 200:
        unknown_reason = (
            f"release manifest unreachable ({PYPI_JSON_URL}, "
            f"HTTP {result.status or 'error'}) — offline, or miri-py is "
            "not yet published"
        )
    else:
        try:
            latest = str(_json.loads(result.body)["info"]["version"])
        except (ValueError, KeyError, TypeError):
            unknown_reason = "release manifest returned an unparsable document"

    if unknown_reason:
        payload = UpdatePayload(current=current)
        click.echo(f"warning: {unknown_reason}", err=True)
        if miri_ctx.json_output:
            emit_success(payload)
        else:
            click.echo(
                f"miri-py {current} — update status unknown " "(manifest unreachable)"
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
    )

    if miri_ctx.json_output:
        emit_success(payload)
    elif advisories:
        click.echo(
            f"SECURITY: miri-py {current} is covered by "
            f"{', '.join(advisories)} — {INSTALL_HINT}"
        )
    elif update_available:
        click.echo(
            f"miri-py {latest} is available (you have {current}): {INSTALL_HINT}"
        )
    else:
        click.echo(f"miri-py {current} is up to date")
    return True
