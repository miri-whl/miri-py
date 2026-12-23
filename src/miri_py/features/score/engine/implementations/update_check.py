"""MIRI-PY-023: the update check names an endpoint that answers the question.

Moved out of `identity.py` when standard 0.10.0 added a third update-check
type, `vcs-tags`, and a clause tying the check's channel to the purl's,
which took that module past the size cap.
"""

from __future__ import annotations

import re
from typing import Final
from urllib.parse import urlparse

from miri_framework.purl import Purl

from .....core.naming import normalize_name
from ..constants import (
    PROJECT_PAGE_SEGMENTS,
    PYPI_JSON_PATH_PATTERN,
    PYPI_JSON_PREFIX,
    UPDATE_CHECK_TYPE_PEP700_INDEX,
    UPDATE_CHECK_TYPE_PYPI_JSON,
    UPDATE_CHECK_TYPE_VCS_TAGS,
    UPDATE_CHECK_TYPES,
    VCS_API_HOST_PREFIX,
    VCS_API_PATH_SEGMENT,
    VCS_LISTING_SEGMENTS,
)
from ..context import WheelContext
from ..findings import CheckOutcome
from ..models import CheckDefinition
from ._shared import _is_wellformed_url, _lifecycle_document, _single_violation

#: Compiled once; clause 2 runs per wheel, not per violation.
_PYPI_JSON_URL: Final[re.Pattern[str]] = re.compile(PYPI_JSON_PATH_PATTERN)


def check_update_check(
    context: WheelContext, definition: CheckDefinition
) -> CheckOutcome:
    """MIRI-PY-023: update_check names an endpoint that answers the question.

    This implemented clause 1 of three. Clause 2 asks whether the URL is
    a queryable index endpoint and clause 3 whether the project name in
    it matches the purl, and neither was written, so
    `{"type": "pep700-index", "url": ".../releases"}` passed: the type
    is in the enum and the URL parses. A releases page answers nobody's
    "what is the latest version" query, and a declaration that cannot be
    queried is the same false clean bill MIRI-PY-022 exists to prevent,
    one field over.

    That is the defect class the standards team named for us: a check
    testing the form of a thing without testing that the thing occurs.
    MIRI-PY-020's own docstring records the identical fix, made after
    the same release page passed the same way.

    No clause consults the network. Whether a URL is shaped like an
    index endpoint is a property of the URL.

    Args:
        context: The wheel under analysis.
        definition: The standard definition of this check.

    Returns:
        The check outcome (pass, fail with violations, or skip).
    """
    document = _lifecycle_document(context)
    if document is None:
        return _single_violation(
            definition, context, ["lifecycle.json missing or unparsable"]
        )
    update_check = document.update_check
    problems: list[str] = []
    check_type = update_check.type
    if check_type not in UPDATE_CHECK_TYPES:
        problems.append(
            f"update_check.type {check_type!r} not in {sorted(UPDATE_CHECK_TYPES)}"
        )
    url = update_check.url
    purl = document.identity.purl
    if not _is_wellformed_url(url):
        problems.append(f"update_check.url {url!r} is not a well-formed URL")
    elif check_type == UPDATE_CHECK_TYPE_VCS_TAGS:
        problems.extend(_vcs_listing_problems(url, purl))
    elif check_type in UPDATE_CHECK_TYPES:
        problems.extend(_update_endpoint_problems(check_type, url, purl))
    if check_type in UPDATE_CHECK_TYPES:
        problems.extend(_channel_problems(check_type, purl))
    if problems:
        return _single_violation(definition, context, problems)
    return CheckOutcome.passed(definition)


def _update_endpoint_problems(check_type: str, url: str, purl: str) -> list[str]:
    """Clauses 2 and 3: the URL answers the currency question.

    Args:
        check_type: The declared update-check type.
        url: The declared URL, already known to be well formed.
        purl: `identity.purl`, for the name clause.

    Returns:
        One message per clause that fires; empty when the endpoint is
        shaped like one that serves a version for this project.
    """
    path = (urlparse(url).path or "").lower()
    problems: list[str] = []

    # Clause 2. A page a person reads is not an endpoint a tool queries,
    # and the segments that mark one are the same ones MIRI-PY-020
    # judges a registry by.
    page = next((seg for seg in PROJECT_PAGE_SEGMENTS if seg in path), "")
    if page:
        problems.append(
            f"update_check.url {url!r} points at a project page ({page!r}), "
            "not a queryable index endpoint"
        )
    elif check_type == UPDATE_CHECK_TYPE_PYPI_JSON and not _PYPI_JSON_URL.match(path):
        problems.append(
            f"update_check.url {url!r} is not a PyPI JSON endpoint "
            "(https://<index>/pypi/<name>/json)"
        )
    elif check_type == UPDATE_CHECK_TYPE_PEP700_INDEX and not _names_a_project(path):
        problems.append(
            f"update_check.url {url!r} is an index root, not a simple-index "
            "project URL"
        )

    # Clause 3. The endpoint must name the project the purl names;
    # otherwise currency is read off somebody else's release history.
    if problems:
        return problems
    embedded = _project_in_endpoint(path)
    declared = _purl_project(purl)
    if embedded and declared and normalize_name(embedded) != normalize_name(declared):
        problems.append(
            f"update_check.url names project {embedded!r}, but identity.purl "
            f"names {declared!r}"
        )
    return problems


def _channel_problems(check_type: str, purl: str) -> list[str]:
    """Clause 3 (0.10.0): the update check and the purl name one channel.

    A `vcs-tags` check reads the repository's releases, which is right
    only for a wheel the repository distributes: a `pkg:generic` purl.
    An index type on a `pkg:generic` wheel reads an index the wheel does
    not come from. Either way a consumer learns the latest version from
    somewhere the artifact isn't.

    Args:
        check_type: The declared update-check type.
        purl: `identity.purl`.

    Returns:
        One message when the two disagree, else empty. A purl that does
        not parse is MIRI-PY-019's finding, so this adds none for it.
    """
    parsed = Purl.parse(purl)
    if parsed is None:
        return []
    if check_type == UPDATE_CHECK_TYPE_VCS_TAGS and not parsed.is_generic:
        return [
            f"update_check.type is {UPDATE_CHECK_TYPE_VCS_TAGS!r}, but identity.purl "
            f"{purl!r} names an index channel ({parsed.type!r})"
        ]
    if check_type != UPDATE_CHECK_TYPE_VCS_TAGS and parsed.is_generic:
        return [
            f"update_check.type is {check_type!r}, an index, but identity.purl "
            f"{purl!r} is pkg:generic, distributed from its repository"
        ]
    return []


def _vcs_listing_problems(url: str, purl: str) -> list[str]:
    """Clauses 2 and 4 for `vcs-tags`: a listing a tool can query, for this project.

    The definition asks for "a tags or releases listing that returns
    version strings without a human reading a page". A forge serves the
    same listing twice: a page at `github.com/<o>/<r>/releases` and JSON
    at `api.github.com/repos/<o>/<r>/releases`. The host or an `/api/`
    segment tells them apart, and the path must end at a tags or
    releases listing (or the latest release).

    Args:
        url: The declared URL, already known to be well formed.
        purl: `identity.purl`, for the name clause.

    Returns:
        One message per clause that fires.
    """
    parsed_url = urlparse(url)
    host = (parsed_url.hostname or "").lower()
    path = (parsed_url.path or "").lower()
    segments = [segment for segment in path.split("/") if segment]
    is_api = host.startswith(VCS_API_HOST_PREFIX) or VCS_API_PATH_SEGMENT in segments
    lists_versions = any(segment in VCS_LISTING_SEGMENTS for segment in segments[-2:])
    if not (is_api and lists_versions):
        return [
            f"update_check.url {url!r} is not a tags or releases listing a tool "
            "can query (for example https://api.github.com/repos/<owner>/<repo>"
            "/releases)"
        ]
    embedded = _vcs_project(segments)
    declared = _purl_project(purl)
    if embedded and declared and normalize_name(embedded) != normalize_name(declared):
        return [
            f"update_check.url names repository {embedded!r}, but identity.purl "
            f"names {declared!r}"
        ]
    return []


def _vcs_project(segments: list[str]) -> str:
    """The repository name a forge's API path embeds, when it has one.

    `/repos/<owner>/<repo>/...` (GitHub, Gitea) names it directly.
    GitLab's `/api/v4/projects/<id>/...` takes a number or an encoded
    `group%2Fproject`; only the second names a project.

    Args:
        segments: The URL path's segments, lower-cased.

    Returns:
        The repository name, or an empty string when the path names none.
    """
    for marker, offset in (("repos", 2), ("projects", 1)):
        if marker in segments:
            position = segments.index(marker) + offset
            if position < len(segments):
                name = segments[position].replace("%2f", "/").rsplit("/", 1)[-1]
                return "" if name.isdigit() else name
    return ""


def _names_a_project(path: str) -> bool:
    """Whether a simple-index path reaches a project rather than the root.

    `https://index.example/simple/` serves the project list and answers
    no question about one project's versions, so clause 2 refuses it.

    Args:
        path: The URL path, lower-cased.

    Returns:
        True when the path carries a project segment.
    """
    return len([segment for segment in path.split("/") if segment]) >= 2


def _project_in_endpoint(path: str) -> str:
    """The project name an update endpoint embeds, when it has one.

    Args:
        path: The URL path, lower-cased.

    Returns:
        The project segment, or an empty string when the shape carries
        none to compare.
    """
    segments = [segment for segment in path.split("/") if segment]
    if not segments:
        return ""
    if segments[0] == PYPI_JSON_PREFIX and len(segments) >= 2:
        return segments[1]
    # A PEP 691/700 simple-index project URL ends in the project.
    return segments[-1]


def _purl_project(purl: str) -> str:
    """The distribution name a purl carries.

    Args:
        purl: The declared package URL.

    Returns:
        The last path component before the version, or an empty string
        when the purl does not parse.
    """
    parsed = Purl.parse(purl)
    return parsed.name if parsed is not None else ""
