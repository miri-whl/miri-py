"""Finding and reading the SBOM a CLI's `--describe` names for its release.

The URL comes from the subject's own output, so the judge fetches it only
through `miri_framework.http`, which refuses anything but https to a public
address and re-checks every redirect. A GitHub token from the judge's
environment goes only to the GitHub API, as `check-update` sends it.

What came back is one of three answers. The document is there; the host
said clearly that it is not; or the judge could not tell. Only the first
two can pass or fail a check. The third is a forfeit, because a private
repository's assets answer 404 to a request without a token, and a judge
that read that 404 as "missing" would fail a tool for the judge's own lack
of access.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from enum import StrEnum
from http import HTTPStatus
from pathlib import Path
from typing import Final
from urllib.parse import urlsplit

from pydantic import BaseModel, ConfigDict, Field, JsonValue, ValidationError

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

#: CycloneDX's JSON marker, and its XML namespace.
CYCLONEDX: Final[str] = "CycloneDX"
CYCLONEDX_XML_NAMESPACE: Final[str] = "cyclonedx.org/schema/bom"
#: How an SPDX document opens, in JSON and in tag-value form.
SPDX_PREFIX: Final[str] = "SPDX-"
SPDX_TAG_VALUE: Final[str] = "SPDXVersion: SPDX-"

NOT_AN_SBOM: Final[str] = "{where} is not a CycloneDX or SPDX document"
NOT_THIS_RELEASE: Final[str] = (
    "{where} lists no component at version {version}, so it does not "
    "describe the release under test"
)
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
class SbomLookup:
    """One answer to "where is the SBOM?".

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


def look_up(reference: str, base: Path | None) -> SbomLookup:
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
        return SbomLookup(Found.UNKNOWN, why=NOT_HTTPS.format(url=reference))
    return _fetch(reference)


def _read_file(reference: str, base: Path | None) -> SbomLookup:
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
        return SbomLookup(Found.MISSING, why=NO_FILE.format(path=path))
    return SbomLookup(Found.PRESENT, content=path.read_bytes())


def _fetch(url: str) -> SbomLookup:
    """Fetch an SBOM URL, through the API when it is a private GitHub asset.

    Args:
        url: The https URL.

    Returns:
        The lookup.
    """
    plain = http_fetch_bytes(url)
    if plain.ok():
        return SbomLookup(Found.PRESENT, content=plain.content)
    on_github = ReleaseLink.parse(url)
    if on_github is None:
        if plain.status in GONE:
            return SbomLookup(
                Found.MISSING, why=UNREADABLE.format(url=url, status=plain.status)
            )
        return SbomLookup(Found.UNKNOWN, why=_failure(url, plain.status))
    token = github_token()
    if token is None:
        return SbomLookup(
            Found.UNKNOWN, why=NO_TOKEN.format(status=plain.status, url=url)
        )
    return _through_the_api(on_github, token)


def _through_the_api(link: ReleaseLink, token: str) -> SbomLookup:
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
        return SbomLookup(Found.UNKNOWN, why=why)
    release_url = (
        RELEASE_LATEST.format(owner=owner, repo=repo)
        if link.tag is None
        else RELEASE_BY_TAG.format(owner=owner, repo=repo, tag=tag)
    )
    answer = http_fetch(release_url, accept=GITHUB_API_ACCEPT, bearer_token=token)
    if answer.not_found():
        return SbomLookup(
            Found.MISSING, why=NO_RELEASE.format(owner=owner, repo=repo, tag=tag)
        )
    release = GitHubRelease.parse(answer.body) if answer.ok() else None
    if release is None:
        return SbomLookup(Found.UNKNOWN, why=_failure(release_url, answer.status))
    attached = release.asset_named(asset)
    if attached is None:
        why = NO_ASSET.format(tag=tag, owner=owner, repo=repo, asset=asset)
        return SbomLookup(Found.MISSING, why=why)
    if not attached.url.startswith(GITHUB_API_ROOT):
        return SbomLookup(Found.UNKNOWN, why=_failure(attached.url, 0))
    content = http_fetch_bytes(attached.url, accept=OCTET_STREAM, bearer_token=token)
    if not content.ok():
        return SbomLookup(Found.UNKNOWN, why=_failure(attached.url, content.status))
    return SbomLookup(Found.PRESENT, content=content.content)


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


class Component(BaseModel):
    """A CycloneDX component, as far as a version and nested parts.

    Attributes:
        version: Its version, when it states one.
        components: The components inside it.
    """

    model_config = ConfigDict(frozen=True, extra="ignore")

    version: JsonValue = None
    components: list[Component] = Field(default_factory=list)

    def versions(self) -> list[JsonValue]:
        """This component's version and those of every part inside it.

        Returns:
            The versions, outermost first.
        """
        found: list[JsonValue] = [self.version]
        for part in self.components:
            found.extend(part.versions())
        return found


class CycloneDxMetadata(BaseModel):
    """CycloneDX's `metadata`, as far as the component it describes.

    Attributes:
        component: The thing the document is about, when it says.
    """

    model_config = ConfigDict(frozen=True, extra="ignore")

    component: Component | None = None


class SpdxPackage(BaseModel):
    """An SPDX package, as far as its version.

    Attributes:
        version_info: Its version, when it states one.
    """

    model_config = ConfigDict(frozen=True, extra="ignore", populate_by_name=True)

    version_info: JsonValue = Field(default=None, alias="versionInfo")


class SbomDocument(BaseModel):
    """The slice of a CycloneDX or SPDX JSON document the check reads.

    Attributes:
        bom_format: CycloneDX's format marker.
        spdx_version: SPDX's version marker.
        metadata: CycloneDX's metadata.
        components: CycloneDX's component list.
        packages: SPDX's package list.
    """

    model_config = ConfigDict(frozen=True, extra="ignore", populate_by_name=True)

    bom_format: JsonValue = Field(default=None, alias="bomFormat")
    spdx_version: JsonValue = Field(default=None, alias="spdxVersion")
    metadata: CycloneDxMetadata = Field(default_factory=CycloneDxMetadata)
    components: list[Component] = Field(default_factory=list)
    packages: list[SpdxPackage] = Field(default_factory=list)

    def is_sbom(self) -> bool:
        """Whether the document says it is CycloneDX or SPDX.

        Returns:
            True for either format's marker.
        """
        spdx = isinstance(self.spdx_version, str) and self.spdx_version.startswith(
            SPDX_PREFIX
        )
        return self.bom_format == CYCLONEDX or spdx

    def versions(self) -> list[JsonValue]:
        """Every version the document gives a component or package.

        Returns:
            The versions.
        """
        found: list[JsonValue] = []
        if self.metadata.component is not None:
            found.extend(self.metadata.component.versions())
        for component in self.components:
            found.extend(component.versions())
        found.extend(package.version_info for package in self.packages)
        return found


def sbom_problems(content: bytes, version: str, where: str) -> list[str]:
    """What keeps a document from being this release's SBOM.

    A JSON document must carry CycloneDX's or SPDX's marker and list a
    component or package at the release's version. CycloneDX XML and SPDX
    tag-value are recognised by their markers, and their version is
    looked for as text, which is a weaker test than the JSON one.

    Args:
        content: The bytes found.
        version: The release under test, from `identity.version`.
        where: The URL or path, for the messages.

    Returns:
        The problems; empty when the document is the release's SBOM.
    """
    text = content.decode("utf-8", "replace")
    try:
        parsed = json.loads(text)
    except ValueError:
        parsed = None
    if isinstance(parsed, dict):
        try:
            document = SbomDocument.model_validate(parsed)
        except ValidationError:
            return [NOT_AN_SBOM.format(where=where)]
        if not document.is_sbom():
            return [NOT_AN_SBOM.format(where=where)]
        if version not in document.versions():
            return [NOT_THIS_RELEASE.format(where=where, version=version)]
        return []
    if CYCLONEDX_XML_NAMESPACE not in text and SPDX_TAG_VALUE not in text:
        return [NOT_AN_SBOM.format(where=where)]
    if version not in text:
        return [NOT_THIS_RELEASE.format(where=where, version=version)]
    return []
