"""Whether `check-update` raises urgency when an advisory covers the running version.

The judge does the join itself. It asks each source `--describe` marks
authoritative for the tool whether a record covers the version
`check-update` reports as current, and compares what it found with the
`urgency` and `advisories` the subject answered. The standard says this
check needs the network, so the runner skips it without `--network`, and a
source the judge can't read is a forfeit unless another source already
names a covering record.
"""

from __future__ import annotations

from pathlib import Path
from typing import Final

from ..artifact import ArtifactContext
from ..cli.distribution import OsvResponse, UpdateUrgency, covering_records
from ..engine.findings import CheckOutcome, SkipReason
from ..engine.models import CheckDefinition
from ..http import http_fetch
from ..operators.described import AdvisorySource, Identity
from .blocks import fail, judged
from .composition import program_folder
from .describe import LOCATION_DESCRIBE, subject_of
from .remote import Found, look_up
from .updates import (
    CHECK_UPDATE_ARGV,
    FIELD_URGENCY,
    LOCATION_CHECK_UPDATE,
    NOT_JSON,
    NOT_RUN,
    UpdateAnswer,
    read_answer,
)

NO_AUTHORITY: Final[str] = (
    "--describe marks no advisory source authoritative for the tool, so no "
    "record can be joined against it"
)
CLEAN: Final[str] = "the authoritative sources name no record covering {version}"
NOT_SECURITY: Final[str] = "{ids} cover {version}, but urgency is {urgency!r}"
OMITTED: Final[str] = (
    "an update is reported available and advisories omits {ids}, which cover "
    "{version}"
)
NO_CURRENT: Final[str] = (
    "neither check-update's current nor identity.version names a version"
)


def _query(url: str, purl: str, version: str) -> list[str] | None:
    """Ask an OSV query endpoint which records cover a version.

    Args:
        url: The source's endpoint.
        purl: The tool's purl, without its version.
        version: The running version.

    Returns:
        The covering ids, or None when the endpoint gave no readable answer.
    """
    result = http_fetch(url, json_body={"package": {"purl": purl}, "version": version})
    response = OsvResponse.of(result.body) if result.ok() else None
    return response.identifiers() if response is not None else None


def _archive(url: str, version: str, base: Path | None) -> list[str] | None:
    """Read an OSV offline archive for the records that cover a version.

    Args:
        url: The archive's path or URL.
        version: The running version.
        base: Where a relative path starts: the subject's program folder.

    Returns:
        The covering ids, or None when the archive couldn't be read.
    """
    lookup = look_up(url, base)
    if lookup.found is not Found.PRESENT:
        return None
    return covering_records(lookup.content, version)


def covering(
    entries: list[AdvisorySource],
    identity: Identity,
    version: str,
    base: Path | None,
) -> tuple[list[str], bool]:
    """The records the authoritative sources say cover a version.

    Args:
        entries: The authoritative sources.
        identity: The tool's identity, for its purl.
        version: The running version.
        base: Where a relative archive path starts.

    Returns:
        The covering ids, sorted and once each, and whether every source
        gave a readable answer.
    """
    purl = identity.purl_base()
    ids: set[str] = set()
    complete = True
    for entry in entries:
        if entry.type is None:
            continue
        if entry.url is None:
            answer = None
        elif entry.type.is_queried():
            answer = _query(entry.url, purl, version) if purl else None
        else:
            answer = _archive(entry.url, version, base)
        if answer is None:
            complete = False
        else:
            ids.update(answer)
    return sorted(ids), complete


def _version(answer: UpdateAnswer, identity: Identity) -> str | None:
    """The running version: `check-update`'s current, else `--describe`'s.

    Args:
        answer: What check-update said.
        identity: The tool's identity.

    Returns:
        The version, or None when neither names one.
    """
    return answer.current or identity.version or None


def check_security_urgency(
    context: ArtifactContext, definition: CheckDefinition
) -> CheckOutcome:
    """`urgency` is `security` when an authoritative record covers the running version.

    Clauses: a record in an authoritative source covers the running
    version and `urgency` is anything else; or an update is reported
    available and `advisories` omits a covering record. A tool with no
    authoritative source has nothing to join and passes, saying so.

    Args:
        context: The subject, as the runner passes it.
        definition: The check.

    Returns:
        Skipped as network unavailable when a source couldn't be read and
        none named a covering record; failed when a clause fires; passed
        otherwise.
    """
    subject = subject_of(context)
    reading = subject.describe()
    declared = reading.blocks()
    if declared is None:
        return fail(definition, [reading.blocks_problem()], LOCATION_DESCRIBE)
    entries = declared.advisory_sources or ()
    authorities = [entry for entry in entries if entry.covers_the_tool()]
    if not authorities:
        return CheckOutcome.passed(definition, evidence=NO_AUTHORITY)
    attempt = subject.attempt(CHECK_UPDATE_ARGV)
    if attempt.ran is None:
        problem = NOT_RUN.format(problem=attempt.problem)
        return fail(definition, [problem], LOCATION_CHECK_UPDATE)
    answer = read_answer(attempt.ran)
    if answer is None:
        return fail(definition, [NOT_JSON], LOCATION_CHECK_UPDATE)
    version = _version(answer, declared.identity)
    if version is None:
        return fail(definition, [NO_CURRENT], LOCATION_CHECK_UPDATE)
    ids, complete = covering(
        authorities, declared.identity, version, program_folder(subject)
    )
    if not ids:
        if not complete:
            return CheckOutcome.skipped(definition, SkipReason.NETWORK_UNAVAILABLE)
        return CheckOutcome.passed(definition, evidence=CLEAN.format(version=version))
    problems = []
    shown = ", ".join(ids)
    if answer.urgency != UpdateUrgency.SECURITY:
        problems.append(
            NOT_SECURITY.format(
                ids=shown, version=version, urgency=answer.written(FIELD_URGENCY)
            )
        )
    omitted = [record for record in ids if record not in answer.advisories]
    if answer.update_available is True and omitted:
        problems.append(OMITTED.format(ids=", ".join(omitted), version=version))
    return judged(definition, problems, LOCATION_CHECK_UPDATE)
