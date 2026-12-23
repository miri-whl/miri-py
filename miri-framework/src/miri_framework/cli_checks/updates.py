"""Rules for how a CLI answers about its own updates, and only when asked.

`check-update --json` is the one command the standard names for it. Rule
025 runs it as the subject would run anywhere, network and all, since the
subject does the fetching. Rule 027 runs it behind the network trap, which
refuses every connection, and asks for the offline answer. Rule 026 runs the
other commands the subject declares safe, bare and behind the trap, and asks
that none of them reaches the update host or prints update text.
"""

from __future__ import annotations

import json
import re
import subprocess
from typing import Final
from urllib.parse import urlsplit

from pydantic import BaseModel, ConfigDict, JsonValue, ValidationError

from ..artifact import ArtifactContext
from ..cli.distribution import UpdateUrgency
from ..engine.findings import CheckOutcome, SkipReason
from ..engine.models import CheckDefinition
from ..operators.cli_subject import CliSubject, Observed, Ran
from ..operators.cli_trap import TRAP_LIMIT
from .blocks import fail, judged
from .describe import LOCATION_DESCRIBE, subject_of

CHECK_UPDATE: Final[str] = "check-update"
CHECK_UPDATE_ARGV: Final[tuple[str, ...]] = (CHECK_UPDATE, "--json")
VERSION_ARGV: Final[tuple[str, ...]] = ("--version",)
LOCATION_CHECK_UPDATE: Final[str] = "check-update --json"
#: The keys the §5.1 shape must carry.
REQUIRED_KEYS: Final[tuple[str, ...]] = (
    "schema_version",
    "current",
    "latest",
    "update_available",
    "urgency",
)
URGENCIES: Final[tuple[str, ...]] = tuple(member.value for member in UpdateUrgency)
#: The first thing in `--version`'s output that looks like a version.
VERSION_TOKEN: Final[re.Pattern[str]] = re.compile(
    r"\d+(?:\.\d+)+(?:[-+.]?[0-9A-Za-z]+(?:\.[0-9A-Za-z]+)*)?"
)
#: Update text: a notice that an update is available, or a prompt to run
#: one. Matched on each line of an ordinary command's output.
UPDATE_NOTICES: Final[tuple[re.Pattern[str], ...]] = (
    re.compile(
        r"\b(?:update|upgrade|new(?:er)? version)\b[^\n]{0,60}?\bavailable\b", re.I
    ),
    re.compile(r"\brun\b[^\n]{0,60}?\bto (?:update|upgrade)\b", re.I),
)
KEY_UPDATE_CHECK: Final[str] = "update_check"
KEY_URL: Final[str] = "url"

NOT_RUN: Final[str] = "check-update --json did not finish: {problem}"
EXITED: Final[str] = "check-update --json exited {code}"
NOT_JSON: Final[str] = "check-update --json printed no single JSON object on stdout"
MISSING_KEYS: Final[str] = "check-update --json lacks {keys}"
BAD_URGENCY: Final[str] = (
    "urgency is {urgency}, not one of none, routine, recommended, security"
)
BAD_LATEST: Final[str] = "latest is {latest}, neither a version string nor null"
NO_VERSION: Final[str] = "--version printed no version to compare current with"
WRONG_CURRENT: Final[str] = "current is {current!r}, where --version says {version!r}"
ERROR_OBJECT: Final[str] = (
    "offline, check-update --json answered with an error object instead of "
    "the shape with update_available null"
)
STALE: Final[str] = (
    "offline, update_available is {answer}, though the trap refused every "
    "connection ({hosts}): the manifest was never reached"
)
NOTHING_SAFE: Final[str] = (
    "--describe declares no command safe to run bare, so no ordinary command ran"
)
REACHED_UPDATE_HOST: Final[str] = (
    "{command} reached {host}, the update host, though only check-update may"
)
PRINTED_NOTICE: Final[str] = "{command} printed update text on {stream}: {line!r}"
RAN_BARE: Final[str] = (
    "ran {commands} bare behind the trap; {limit}. Update-check cache files "
    "are not judged"
)


class UpdateAnswer(BaseModel):
    """`check-update --json`'s answer, as the rules read it.

    Typed loosely: a wrong type is a finding, not an error to raise.

    Attributes:
        schema_version: The shape's version.
        current: The running version.
        latest: The newest release, or null when unknown.
        update_available: True, false, or null when unknown.
        urgency: One of the standard's four.
        advisories: Records covering the running version.
        manifest: The endpoint consulted.
        ok: The envelope's flag, when it carries one.
        error: An error object, when it answers with one.
    """

    model_config = ConfigDict(frozen=True, extra="ignore")

    schema_version: JsonValue = None
    current: JsonValue = None
    latest: JsonValue = None
    update_available: JsonValue = None
    urgency: JsonValue = None
    advisories: JsonValue = None
    manifest: JsonValue = None
    ok: JsonValue = None
    error: JsonValue = None

    def missing(self) -> list[str]:
        """The §5.1 keys the answer doesn't carry.

        Returns:
            Their names, in the standard's order.
        """
        return [key for key in REQUIRED_KEYS if key not in self.model_fields_set]

    def is_error(self) -> bool:
        """Whether the answer is an error envelope rather than the shape.

        Returns:
            True when it carries an error object or says ok: false.
        """
        return self.error is not None or self.ok is False


def read_answer(ran: Ran) -> UpdateAnswer | None:
    """Read `check-update --json`'s stdout.

    Args:
        ran: What the invocation did.

    Returns:
        The answer, or None when stdout is not a single JSON object.
    """
    try:
        document = json.loads(ran.stdout)
    except ValueError:
        return None
    if not isinstance(document, dict):
        return None
    try:
        return UpdateAnswer.model_validate(document)
    except ValidationError:
        return None


def run_plain(subject: CliSubject, argv: tuple[str, ...]) -> Ran | str:
    """Run the subject as it would run anywhere.

    Args:
        subject: The CLI.
        argv: The arguments.

    Returns:
        What it did, or why it didn't finish.
    """
    try:
        return subject.run(argv)
    except (OSError, subprocess.TimeoutExpired) as error:
        return str(error)


def running_version(subject: CliSubject) -> str | None:
    """The version `--version` prints.

    Args:
        subject: The CLI.

    Returns:
        The first version-shaped token in its output, or None.
    """
    ran = run_plain(subject, VERSION_ARGV)
    if isinstance(ran, str) or ran.returncode != 0:
        return None
    found = VERSION_TOKEN.search(ran.stdout) or VERSION_TOKEN.search(ran.stderr)
    return found[0] if found else None


def check_update_shape(
    context: ArtifactContext, definition: CheckDefinition
) -> CheckOutcome:
    """`check-update --json` answers with the §5.1 shape, about this version.

    Clauses: it is unrecognised or exits non-zero; stdout is not one JSON
    document or lacks a required key; `urgency` is outside the four; or
    `current` disagrees with `--version`. `latest` must also be a string or
    null, as the shape gives it. The subject runs with the judge's own
    environment, network and all, since fetching is the subject's job.

    Args:
        context: The subject, as the runner passes it.
        definition: The check.

    Returns:
        Failed with one violation per clause that fires; passed otherwise.
    """
    subject = subject_of(context)
    ran = run_plain(subject, CHECK_UPDATE_ARGV)
    if isinstance(ran, str):
        return fail(definition, [NOT_RUN.format(problem=ran)], LOCATION_CHECK_UPDATE)
    problems = [EXITED.format(code=ran.returncode)] if ran.returncode else []
    answer = read_answer(ran)
    if answer is None:
        return fail(definition, [*problems, NOT_JSON], LOCATION_CHECK_UPDATE)
    missing = answer.missing()
    if missing:
        problems.append(MISSING_KEYS.format(keys=", ".join(missing)))
    if "urgency" not in missing and answer.urgency not in URGENCIES:
        problems.append(BAD_URGENCY.format(urgency=repr(answer.urgency)))
    if answer.latest is not None and not isinstance(answer.latest, str):
        problems.append(BAD_LATEST.format(latest=repr(answer.latest)))
    version = running_version(subject)
    if version is None:
        problems.append(NO_VERSION)
    elif "current" not in missing and answer.current != version:
        problems.append(WRONG_CURRENT.format(current=answer.current, version=version))
    return judged(definition, problems, LOCATION_CHECK_UPDATE)


def check_offline_degradation(
    context: ArtifactContext, definition: CheckDefinition
) -> CheckOutcome:
    """Offline, `check-update --json` says "unknown" and exits 0.

    The network is the trap, which refuses every connection. Clauses: a
    non-zero exit; an error object instead of the shape with
    `update_available: null`; and a definite `update_available` although
    the manifest was never reached. That last one needs the trap to have
    seen the request: a client that opens its own sockets passes the trap
    by, so the judge didn't block its network, and the outcome is a
    forfeit (comparison not possible) rather than a failure.

    Args:
        context: The subject, as the runner passes it.
        definition: The check.

    Returns:
        Failed when a clause fires; skipped when the trap saw nothing and
        the answer was definite; passed otherwise.
    """
    observed = subject_of(context).observe(CHECK_UPDATE_ARGV)
    if observed.ran is None:
        problem = NOT_RUN.format(problem=observed.problem)
        return fail(definition, [problem], LOCATION_CHECK_UPDATE)
    problems = (
        [EXITED.format(code=observed.ran.returncode)] if observed.ran.returncode else []
    )
    answer = read_answer(observed.ran)
    if answer is None:
        return fail(definition, [*problems, NOT_JSON], LOCATION_CHECK_UPDATE)
    if answer.is_error() or "update_available" in answer.missing():
        return fail(definition, [*problems, ERROR_OBJECT], LOCATION_CHECK_UPDATE)
    if answer.update_available is not None:
        if not observed.reaches:
            return CheckOutcome.skipped(definition, SkipReason.COMPARISON_NOT_POSSIBLE)
        problems.append(
            STALE.format(
                answer=json.dumps(answer.update_available),
                hosts=", ".join(observed.reaches),
            )
        )
    return judged(definition, problems, LOCATION_CHECK_UPDATE)


def _host(url: JsonValue) -> str | None:
    """The host of a URL a document gives.

    Args:
        url: The value.

    Returns:
        Its host, or None when it isn't a URL with one.
    """
    return urlsplit(url).hostname if isinstance(url, str) else None


def without_port(reached: str) -> str:
    """A host the trap recorded, without the port a CONNECT names.

    Args:
        reached: The host, as `Observed.reaches` gives it.

    Returns:
        The host name alone.
    """
    return urlsplit(f"//{reached}").hostname or reached


def update_hosts(subject: CliSubject) -> frozenset[str]:
    """The hosts an update check talks to.

    The host of `--describe`'s `update_check.url`, and of the `manifest`
    that `check-update --json` names, run behind the trap so that finding
    out reaches nothing.

    Args:
        subject: The CLI.

    Returns:
        The hosts the subject names; empty when it names none.
    """
    document = subject.describe().document or {}
    pointer = document.get(KEY_UPDATE_CHECK)
    declared = _host(pointer.get(KEY_URL)) if isinstance(pointer, dict) else None
    observed = subject.observe(CHECK_UPDATE_ARGV)
    answer = read_answer(observed.ran) if observed.ran is not None else None
    reported = _host(answer.manifest) if answer is not None else None
    return frozenset(host for host in (declared, reported) if host)


def _notices(command: str, observed: Observed) -> list[str]:
    """The update text an ordinary command printed, one problem per line.

    Args:
        command: The command's name.
        observed: Its run.

    Returns:
        One problem per line of either stream that reads as update text.
    """
    if observed.ran is None:
        return []
    streams = (("stdout", observed.ran.stdout), ("stderr", observed.ran.stderr))
    return [
        PRINTED_NOTICE.format(command=command, stream=name, line=line.strip())
        for name, text in streams
        for line in text.splitlines()
        if any(pattern.search(line) for pattern in UPDATE_NOTICES)
    ]


def check_passive_by_default(
    context: ArtifactContext, definition: CheckDefinition
) -> CheckOutcome:
    """No ordinary command checks for updates or talks about them.

    Each command `--describe` declares safe (all four marks false), other
    than `check-update`, runs bare behind the trap. Clauses judged: it
    reaches the update host, or prints update text on stdout or stderr
    (stdin is closed, so the run is not interactive). A host other than
    the update host is left to the open-world check, so one request isn't
    counted twice. The clause on update-check cache files is not judged:
    the run keeps the judge's own home folder.

    Args:
        context: The subject, as the runner passes it.
        definition: The check.

    Returns:
        Skipped as comparison not possible when no command is declared
        safe; failed when a clause fires; passed otherwise.
    """
    subject = subject_of(context)
    reading = subject.describe()
    if reading.document is None:
        return fail(definition, [reading.problem], LOCATION_DESCRIBE)
    ordinary = [
        command.name
        for command in reading.commands
        if command.declared_safe() and command.name != CHECK_UPDATE
    ]
    if not ordinary:
        return CheckOutcome.skipped(definition, SkipReason.COMPARISON_NOT_POSSIBLE)
    hosts = update_hosts(subject)
    problems: list[str] = []
    for command in ordinary:
        observed = subject.observe((command,))
        problems.extend(
            REACHED_UPDATE_HOST.format(command=command, host=host)
            for host in observed.reaches
            if without_port(host) in hosts
        )
        problems.extend(_notices(command, observed))
    if problems:
        return fail(definition, problems, LOCATION_DESCRIBE)
    evidence = RAN_BARE.format(commands=", ".join(ordinary), limit=TRAP_LIMIT)
    return CheckOutcome.passed(definition, evidence=evidence)
