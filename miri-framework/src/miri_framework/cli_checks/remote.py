"""Finding a file a CLI's `--describe` points at: an SBOM, an advisory archive.

The URL comes from the subject's own output, so the judge fetches it only
through `miri_framework.http`, which refuses anything but https to a public
address and re-checks every redirect. A GitHub token from the judge's
environment goes only to the GitHub API, as `check-update` sends it.

What came back is one of three answers. The file is there; the host said
clearly that it is not; or the judge could not tell. Only the first two can
pass or fail a check. The third is a forfeit, because a private
repository's assets answer 404 to a request without a token, and a judge
that read that 404 as "missing" would fail a tool for the judge's own lack
of access.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from enum import StrEnum
from http import HTTPStatus
from pathlib import Path
from typing import Final
from urllib.parse import urlsplit

from ..cli.distribution import GitHubRelease
from ..http import (
    GITHUB_API_ACCEPT,
    GITHUB_API_ROOT,
    HTTPS,
    OCTET_STREAM,
    github_token,
    http_fetch,
    http_fetch_bytes,
)

#: A release download link on github.com: owner, repository, then either a
#: tag or `latest`, then the asset's file name.
GITHUB_DOWNLOAD: Final[re.Pattern[str]] = re.compile(
    r"^https://github\.com/([^/]+)/([^/]+)/releases/"
    r"(?:download/([^/]+)|latest/download)/([^/?#]+)$"
)
#: What the API calls a release by its tag, and the newest one.
RELEASE_BY_TAG: Final[str] = (
    GITHUB_API_ROOT + "repos/{owner}/{repo}/releases/tags/{tag}"
)
RELEASE_LATEST: Final[str] = GITHUB_API_ROOT + "repos/{owner}/{repo}/releases/latest"
REPOSITORY: Final[str] = GITHUB_API_ROOT + "repos/{owner}/{repo}"
#: The answers that say a resource is not there, from a host that needs no
#: credentials to say so.
GONE: Final[frozenset[int]] = frozenset({HTTPStatus.NOT_FOUND, HTTPStatus.GONE})
NO_TOKEN: Final[str] = (
    "GitHub answered {status} for {url} to a request without a token, which "
    "it also answers for a private repository's assets; set GH_TOKEN or "
    "GITHUB_TOKEN"
)
TOKEN_CANNOT_READ: Final[str] = "the token can't read {owner}/{repo} (HTTP {status})"
NO_RELEASE: Final[str] = "{owner}/{repo} has no release {tag}"
NO_ASSET: Final[str] = "release {tag} of {owner}/{repo} has no asset {asset}"
UNREADABLE: Final[str] = "{url} answered HTTP {status}"
UNREACHABLE: Final[str] = "{url} was refused or could not be reached"
NOT_HTTPS: Final[str] = "{url} is not https, and the judge fetches only https"
NO_FILE: Final[str] = "{path} does not exist"
LATEST: Final[str] = "latest"


@dataclass(frozen=True)
class ReleaseLink:
    """A github.com release download link, in parts.

    Attributes:
        owner: The repository's owner.
        repo: The repository.
        tag: The release's tag; None for the newest release.
        asset: The attached file's name.
    """

    owner: str
    repo: str
    tag: str | None
    asset: str

    @classmethod
    def parse(cls, url: str) -> ReleaseLink | None:
        """Read a download link.

        Args:
            url: The URL.

        Returns:
            Its parts, or None when it isn't a github.com release link.
        """
        found = GITHUB_DOWNLOAD.match(url)
        if found is None:
            return None
        owner, repo, tag, asset = found.groups()
        return cls(owner=owner, repo=repo, tag=tag, asset=asset)


class Found(StrEnum):
    """What looking for the SBOM came to."""

    #: The bytes are here.
    PRESENT = "present"
    #: The host said, with authority, that there is nothing there.
    MISSING = "missing"
    #: The judge could not tell.
    UNKNOWN = "unknown"


@dataclass(frozen=True)
class Lookup:
    """One answer to "where is the file?".

    Attributes:
        found: Which of the three answers this is.
        content: The document's bytes, when present.
        why: What settled a missing or unknown answer, for a reader.
    """

    found: Found
    content: bytes = b""
    why: str = ""


def is_remote(reference: str) -> bool:
    """Whether an SBOM reference is a URL rather than a path.

    Args:
        reference: `identity.sbom`, as declared.

    Returns:
        True when it has a scheme.
    """
    return bool(urlsplit(reference).scheme)


def look_up(reference: str, base: Path | None) -> Lookup:
    """Find the SBOM `identity.sbom` names.

    Args:
        reference: The URL or path, as `--describe` gives it.
        base: Where a relative path starts: the folder of the subject's
            program. None when the program could not be found.

    Returns:
        The lookup.
    """
    if not is_remote(reference):
        return _read_file(reference, base)
    if urlsplit(reference).scheme != HTTPS:
        return Lookup(Found.UNKNOWN, why=NOT_HTTPS.format(url=reference))
    return _fetch(reference)


def _read_file(reference: str, base: Path | None) -> Lookup:
    """Read an SBOM the release ships as a file.

    Args:
        reference: The path, absolute or relative to `base`.
        base: The program's folder.

    Returns:
        The lookup.
    """
    path = Path(reference)
    if not path.is_absolute() and base is not None:
        path = base / path
    if not path.is_file():
        return Lookup(Found.MISSING, why=NO_FILE.format(path=path))
    return Lookup(Found.PRESENT, content=path.read_bytes())


def _fetch(url: str) -> Lookup:
    """Fetch an SBOM URL, through the API when it is a private GitHub asset.

    Args:
        url: The https URL.

    Returns:
        The lookup.
    """
    plain = http_fetch_bytes(url)
    if plain.ok():
        return Lookup(Found.PRESENT, content=plain.content)
    on_github = ReleaseLink.parse(url)
    if on_github is None:
        if plain.status in GONE:
            return Lookup(
                Found.MISSING, why=UNREADABLE.format(url=url, status=plain.status)
            )
        return Lookup(Found.UNKNOWN, why=_failure(url, plain.status))
    token = github_token()
    if token is None:
        return Lookup(Found.UNKNOWN, why=NO_TOKEN.format(status=plain.status, url=url))
    return _through_the_api(on_github, token)


def _through_the_api(link: ReleaseLink, token: str) -> Lookup:
    """Fetch a release asset through GitHub's API, with the token.

    The repository is read first, so that a 404 for the release or the
    asset means they are missing, not that the token can't see them.

    Args:
        link: The download link's parts.
        token: The GitHub token.

    Returns:
        The lookup.
    """
    owner, repo, asset = link.owner, link.repo, link.asset
    tag = link.tag or LATEST
    repository = http_fetch(
        REPOSITORY.format(owner=owner, repo=repo),
        accept=GITHUB_API_ACCEPT,
        bearer_token=token,
    )
    if not repository.ok():
        why = TOKEN_CANNOT_READ.format(owner=owner, repo=repo, status=repository.status)
        return Lookup(Found.UNKNOWN, why=why)
    release_url = (
        RELEASE_LATEST.format(owner=owner, repo=repo)
        if link.tag is None
        else RELEASE_BY_TAG.format(owner=owner, repo=repo, tag=tag)
    )
    answer = http_fetch(release_url, accept=GITHUB_API_ACCEPT, bearer_token=token)
    if answer.not_found():
        return Lookup(
            Found.MISSING, why=NO_RELEASE.format(owner=owner, repo=repo, tag=tag)
        )
    release = GitHubRelease.parse(answer.body) if answer.ok() else None
    if release is None:
        return Lookup(Found.UNKNOWN, why=_failure(release_url, answer.status))
    attached = release.asset_named(asset)
    if attached is None:
        why = NO_ASSET.format(tag=tag, owner=owner, repo=repo, asset=asset)
        return Lookup(Found.MISSING, why=why)
    if not attached.url.startswith(GITHUB_API_ROOT):
        return Lookup(Found.UNKNOWN, why=_failure(attached.url, 0))
    content = http_fetch_bytes(attached.url, accept=OCTET_STREAM, bearer_token=token)
    if not content.ok():
        return Lookup(Found.UNKNOWN, why=_failure(attached.url, content.status))
    return Lookup(Found.PRESENT, content=content.content)


def _failure(url: str, status: int) -> str:
    """Why a fetch told the judge nothing.

    Args:
        url: What was fetched.
        status: The HTTP status; zero when no server answered.

    Returns:
        The reason.
    """
    if status:
        return UNREADABLE.format(url=url, status=status)
    return UNREACHABLE.format(url=url)
