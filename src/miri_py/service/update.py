"""Compare this miri with its release manifest (`miri check-update`).

MIRI-CLI-025 asks a tool to say whether a newer release exists, and
MIRI-CLI-027/028 how to say it: an unreachable manifest is the tri-state
"unknown" (a successful answer, never an error), and urgency joins the
running version against the advisory sources `--describe` declares
authoritative. Nothing here prints: the warnings a person should see come
back beside the payload, and each front decides where they go.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Final

from packaging.version import InvalidVersion, Version

from miri_framework.cli.describe import DescribeDocument
from miri_framework.cli.distribution import (
    OsvResponse,
    PyPIRelease,
    UpdatePayload,
    UpdateUrgency,
)
from miri_framework.config import current as _framework_config

from .._version import package_version
from ..constants.cli import PYPI_JSON_URL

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


def covering_advisories(version: str) -> tuple[list[str], str]:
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
    from ..linter.checks.implementations.network import http_fetch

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


@dataclass(frozen=True)
class UpdateComparison:
    """What a release-manifest comparison found.

    Attributes:
        payload: The answer `miri check-update --json` publishes.
        warnings: Why part of the answer is unknown, one line each; the
            CLI prints them on stderr.
    """

    payload: UpdatePayload
    warnings: tuple[str, ...] = ()


def check_update() -> UpdateComparison:
    """Compare the running version with the release manifest.

    Never updates anything. Reads the PyPI JSON manifest and, when a
    release is known, the authoritative advisory sources.

    Returns:
        The comparison, with a warning for each source that did not answer.
    """
    from ..linter.checks.implementations.network import http_fetch

    current = package_version()

    # An unreachable or unparsable manifest is the tri-state "unknown"
    # (MIRI-CLI-027): update_available null, exit 0. Being offline is a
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
        return UpdateComparison(
            payload=UpdatePayload(
                current=current,
                manifest=PYPI_JSON_URL,
                install_hint=install_hint(latest),
            ),
            warnings=(unknown_reason,),
        )

    try:
        update_available = Version(latest) > Version(current)
    except InvalidVersion:
        update_available = latest != current

    # MIRI-CLI-028: urgency is computed by joining the running version
    # against the declared authoritative advisory sources. Fleet policy
    # gates on this field, so reporting `routine` while a record covers
    # the running version demotes a security release to one nobody
    # prioritises.
    advisories, advisory_reason = covering_advisories(current)
    if advisories:
        urgency = UpdateUrgency.SECURITY
    elif update_available:
        urgency = UpdateUrgency.ROUTINE
    else:
        urgency = UpdateUrgency.NONE

    return UpdateComparison(
        payload=UpdatePayload(
            current=current,
            latest=latest,
            update_available=update_available,
            urgency=urgency,
            advisories=advisories,
            manifest=PYPI_JSON_URL,
            install_hint=install_hint(latest),
        ),
        warnings=(advisory_reason,) if advisory_reason else (),
    )
