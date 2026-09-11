"""MIRI check-update command — release-manifest comparison (MIRI-CLI-025)."""

from __future__ import annotations

from enum import StrEnum
from typing import Final

import click
from packaging.version import InvalidVersion, Version
from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    JsonValue,
    ValidationError,
    field_validator,
)

from ...core.version_manager import VersionManager
from ..describe import PYPI_JSON_URL
from ..main import MIRIContext
from ..output import emit_success, json_output_option

INSTALL_HINT: Final[str] = "pip install --upgrade miri-py"
PACKAGE_NAME: Final[str] = "miri-py"


class OsvRecord(BaseModel):
    """One advisory record in an OSV query response.

    Attributes:
        id: The advisory identifier, e.g. `GHSA-xxxx-xxxx-xxxx`.
    """

    model_config = ConfigDict(frozen=True, extra="ignore")

    id: str = Field(default="")


class OsvResponse(BaseModel):
    """What an OSV query endpoint answers with.

    A third party's document, so the parse is total: anything that is
    not the shape claimed reads as an unreachable source rather than
    raising. That is what the bare `except (ValueError, AttributeError)`
    around `.get("vulns")` was for — `AttributeError` because a response
    that parsed to a list rather than an object has no `.get`.

    One behaviour is deliberately different. `{"vulns": "nope"}` used to
    read as a reachable source with no advisories, because `"nope" or []`
    is truthy and iterating a string yields characters that are not
    dicts. That was an accident of the expression, not a decision, and
    it is the one MIRI-CLI-028 warns about: a malformed answer became
    "nothing covers this version". It now reads as unreachable, which is
    what it is. `{"vulns": null}` still reads as an answer of none —
    see the validator below.

    Attributes:
        vulns: The advisory records covering the queried version.
    """

    model_config = ConfigDict(frozen=True, extra="ignore")

    vulns: list[OsvRecord] = Field(default_factory=list)

    @field_validator("vulns", mode="before")
    @classmethod
    def _null_is_no_advisories(cls, value: JsonValue) -> JsonValue:
        """Read an explicit null as an empty list.

        `{"vulns": null}` is an endpoint answering "none", which the
        `.get("vulns") or []` this replaces read correctly. Rejecting it
        would report a source that answered as unreachable, and turn "no
        advisories cover this version" into "could not check" — the one
        distinction MIRI-CLI-028 is about.

        Args:
            value: The raw `vulns` value.

        Returns:
            The value, with null mapped to an empty list.
        """
        return [] if value is None else value

    @classmethod
    def of(cls, body: str) -> OsvResponse | None:
        """Parse one endpoint's response body.

        Args:
            body: The raw response body.

        Returns:
            The response, or None when it is not a readable OSV answer.
        """
        try:
            return cls.model_validate_json(body)
        except (ValueError, ValidationError):
            return None

    def identifiers(self) -> list[str]:
        """The advisory identifiers this response names.

        Returns:
            One identifier per record that carries a non-empty one.
        """
        return [record.id for record in self.vulns if record.id]


class PyPIReleaseInfo(BaseModel):
    """The `info` block of a PyPI JSON release manifest.

    Attributes:
        version: The latest published version.
    """

    model_config = ConfigDict(frozen=True, extra="ignore")

    version: str = Field(default="")


class PyPIRelease(BaseModel):
    """A PyPI JSON API release manifest, as this command reads it.

    Attributes:
        info: The release block naming the latest version.
    """

    model_config = ConfigDict(frozen=True, extra="ignore")

    info: PyPIReleaseInfo = Field(default_factory=PyPIReleaseInfo)

    @classmethod
    def version_in(cls, body: str) -> str:
        """The latest version a manifest body names.

        Args:
            body: The raw response body.

        Returns:
            The version, or "" when the document is unreadable or names
            none — which the caller reports as the tri-state "unknown"
            rather than as an error (MIRI-CLI-027).
        """
        try:
            return cls.model_validate_json(body).info.version
        except (ValueError, ValidationError):
            return ""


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
            f"HTTP {result.status or 'error'}) — offline, or miri-py is "
            "not yet published"
        )
    else:
        latest = PyPIRelease.version_in(result.body)
        if not latest:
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
