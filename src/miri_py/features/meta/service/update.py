"""Compare this miri with its release manifest (`miri check-update`).

MIRI-CLI-025 asks a tool to say whether a newer release exists, and
MIRI-CLI-027/028 how to say it: an unreachable manifest is the tri-state
"unknown" (a successful answer, never an error), and urgency joins the
running version against the advisory sources `--describe` declares
authoritative. Nothing here prints: the warnings a person should see come
back beside the payload, and each front decides where they go.

The manifest is GitHub's latest-release document for miri's private
repository, so it answers only with a token. One read from GH_TOKEN or
GITHUB_TOKEN is sent to that host and to no other.
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from typing import Final

from packaging.version import InvalidVersion, Version

from miri_framework.cli.describe import AdvisorySource, DescribeDocument
from miri_framework.cli.distribution import (
    GitHubRelease,
    OsvResponse,
    UpdatePayload,
    UpdateUrgency,
    covering_records,
)
from miri_framework.config import current as _framework_config

from ...._version import package_version
from ....constants.cli import (
    GITHUB_API_ACCEPT,
    GITHUB_API_ROOT,
    LATEST_RELEASE_URL,
    OCTET_STREAM,
    RELEASE_TOKEN_VARIABLES,
)
from ....core.lifecycle import AdvisorySourceKind
from .identity import ADVISORY_SOURCES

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
#: Why the manifest could not be read, when it could not.
ERROR_MANIFEST_UNREACHABLE: Final[str] = (
    "release manifest unreachable ({url}, HTTP {status}): offline, or no "
    "token that can read miri-whl/miri-py in {variables}"
)
ERROR_MANIFEST_UNPARSABLE: Final[str] = (
    "release manifest returned an unparsable document"
)
#: The standard's words for a tool no advisory source covers (the
#: describe schema's `advisory_coverage`: a consumer reading `none` MUST
#: say this and MUST NOT report "no known vulnerabilities").
ERROR_NO_ADVISORY_SOURCE: Final[str] = "no advisory source covers this artifact"


def release_token() -> str | None:
    """The token `check-update` sends to GitHub, if the environment has one.

    Returns:
        The first of GH_TOKEN and GITHUB_TOKEN that is set and not empty,
        or None.
    """
    return next(
        (os.environ[name] for name in RELEASE_TOKEN_VARIABLES if os.environ.get(name)),
        None,
    )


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


def covering_advisories(
    version: str,
    sources: tuple[AdvisorySource, ...] = ADVISORY_SOURCES,
    release: GitHubRelease | None = None,
) -> tuple[list[str], str]:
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
        sources: The declared sources; miri's own unless a test supplies
            others.
        release: The latest release, whose assets hold an `osv-local`
            archive; None when the manifest could not be read.

    Returns:
        (identifiers, reason) — reason is empty when a source answered.
    """
    authoritative = DescribeDocument(
        advisory_sources=list(sources)
    ).authoritative_sources()
    if not authoritative:
        return [], ERROR_NO_ADVISORY_SOURCE

    identifiers: list[str] = []
    unreachable: list[str] = []
    for source in authoritative:
        found = _query(source, version, release)
        if found is None:
            unreachable.append(source.url)
            continue
        identifiers.extend(found)

    if unreachable and not identifiers:
        return [], f"advisory source unreachable ({', '.join(unreachable)})"
    return sorted(set(identifiers)), ""


def _query(
    source: AdvisorySource, version: str, release: GitHubRelease | None
) -> list[str] | None:
    """Ask one advisory source which records cover a version.

    Args:
        source: The source, by kind.
        version: The running version.
        release: The latest release, for an `osv-local` archive.

    Returns:
        The covering ids, or None when the source could not be read. An
        `osv-internal` endpoint is never read: none is declared, and its
        query shape is the deployment's own.
    """
    if source.type == AdvisorySourceKind.OSV:
        return _query_osv(source, version)
    if source.type == AdvisorySourceKind.OSV_LOCAL:
        return _query_archive(source, version, release)
    return None


def _query_osv(source: AdvisorySource, version: str) -> list[str] | None:
    """Ask an OSV query endpoint.

    Args:
        source: The endpoint and its ecosystem.
        version: The running version.

    Returns:
        The covering ids, or None when it did not answer with a response.
    """
    from ....core.http import http_fetch

    result = http_fetch(
        source.url,
        json_body={
            "package": {"name": PACKAGE_NAME, "ecosystem": source.ecosystem},
            "version": version,
        },
    )
    response = OsvResponse.of(result.body) if result.ok() else None
    return response.identifiers() if response is not None else None


def _query_archive(
    source: AdvisorySource, version: str, release: GitHubRelease | None
) -> list[str] | None:
    """Read an OSV archive attached to the latest release.

    The declared URL ends in the archive's file name. The repository is
    private, so the file is fetched through the API's asset URL with the
    release token, which goes only to the API host.

    Args:
        source: The archive's declared location.
        version: The running version.
        release: The latest release.

    Returns:
        The covering ids, or None when the archive is missing or unreadable.
    """
    from ....core.http import http_fetch_bytes

    name = source.url.rsplit("/", 1)[-1]
    asset = release.asset_named(name) if release is not None else None
    if asset is None:
        return None
    token = release_token() if asset.url.startswith(GITHUB_API_ROOT) else None
    result = http_fetch_bytes(asset.url, accept=OCTET_STREAM, bearer_token=token)
    return covering_records(result.content, version) if result.ok() else None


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

    Never updates anything. Reads GitHub's latest-release document and,
    when a release is known, the authoritative advisory sources.

    Returns:
        The comparison, with a warning for each source that did not answer.
    """
    from ....core.http import http_fetch

    current = package_version()

    # An unreachable or unparsable manifest is the tri-state "unknown"
    # (MIRI-CLI-027): update_available null, exit 0. Being offline is a
    # successful answer, never an error envelope.
    result = http_fetch(
        LATEST_RELEASE_URL,
        accept=GITHUB_API_ACCEPT,
        bearer_token=release_token(),
    )
    release = GitHubRelease.parse(result.body) if result.ok() else None
    latest = release.version() if release is not None else ""
    unknown_reason = ""
    if not result.ok():
        unknown_reason = ERROR_MANIFEST_UNREACHABLE.format(
            url=LATEST_RELEASE_URL,
            status=result.status or "error",
            variables=" or ".join(RELEASE_TOKEN_VARIABLES),
        )
    elif not latest:
        unknown_reason = ERROR_MANIFEST_UNPARSABLE

    if unknown_reason:
        return UpdateComparison(
            payload=UpdatePayload(
                current=current,
                manifest=LATEST_RELEASE_URL,
                install_hint=install_hint(latest),
            ),
            warnings=(unknown_reason,),
        )

    try:
        update_available = Version(latest) > Version(current)
    except InvalidVersion:
        update_available = latest != current

    advisories, advisory_reason = covering_advisories(current, release=release)
    return UpdateComparison(
        payload=UpdatePayload(
            current=current,
            latest=latest,
            update_available=update_available,
            urgency=UpdateUrgency.of(advisories, update_available),
            advisories=advisories,
            manifest=LATEST_RELEASE_URL,
            install_hint=install_hint(latest),
        ),
        warnings=(advisory_reason,) if advisory_reason else (),
    )
