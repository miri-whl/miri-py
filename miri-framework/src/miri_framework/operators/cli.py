"""cli.* operators: the family's own command-line contract, executed.

The `cli` check family is behavioural: each check states what an
invocation of the subject must do: exit codes, the machine envelope on
stdout, what raw output may never contain. A rule supplies argv and
expectations; the subject comes from the run (`cli_subject.CliSubject`),
so the same rule file drives any product.

A rule may name the commands it needs by what they are instead of by
name: `command` selects from the subject's `--describe`, and `{command}`
in the argv and the expectations stands for the one chosen, or for each
of them with `each`. `{removed_surface}` in the argv stands for each
surface a release removed (the previous release's `--describe` diffed
against the current one, and the subject's declarations), `{declared_codes}`
in an `in` list for the codes it adds to the standard's, and
`{describe:<dotted.path>}` for a value in the subject's `--describe`.
"""

from __future__ import annotations

import json
import re
import subprocess
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from typing import Final

from ..engine.findings import CheckOutcome, SkipReason, Violation
from ..engine.models import CheckDefinition
from ..json_types import JsonValue
from .cli_subject import CliSubject, CommandSelector, Ran
from .expectations import (
    OP_EQ,
    OP_IN,
    OP_MATCHES,
    OP_NE,
    field_violations,
    scalar_at,
)

KEY_EXIT_CODE: Final[str] = "exit_code"
KEY_STDOUT_JSON: Final[str] = "stdout_json"
KEY_STDOUT_MATCHES: Final[str] = "stdout_matches"
KEY_STDOUT_NOT_MATCHES: Final[str] = "stdout_not_matches"
KEY_STDERR_MATCHES: Final[str] = "stderr_matches"
KEY_STDERR_NOT_MATCHES: Final[str] = "stderr_not_matches"
#: The expectation keys whose entries are regular expressions.
PATTERN_KEYS: Final[tuple[str, ...]] = (
    KEY_STDOUT_MATCHES,
    KEY_STDOUT_NOT_MATCHES,
    KEY_STDERR_MATCHES,
    KEY_STDERR_NOT_MATCHES,
)

COMMAND_TOKEN: Final[str] = "{command}"
REMOVED_SURFACE_TOKEN: Final[str] = "{removed_surface}"
DECLARED_CODES_TOKEN: Final[str] = "{declared_codes}"
DESCRIBE_FIELD: Final[re.Pattern[str]] = re.compile(r"\{describe:([A-Za-z0-9_.]+)\}")
#: How many invocations of one rule run at once.
PARALLEL_RUNS: Final[int] = 8
#: The exit status of a usage error, which is how a CLI refuses an
#: invocation its parser doesn't accept.
EXIT_USAGE: Final[int] = 2

ERROR_NO_SUBJECT: Final[str] = (
    "no subject configured for this family - miri.yaml must declare "
    "families.<family>.subject"
)
ERROR_NO_DESCRIBE: Final[str] = (
    "the rule chooses its command from the subject's --describe, which is "
    "not usable: {problem}"
)
ERROR_NO_COMMAND: Final[str] = (
    "the subject's --describe lists no command this rule can use ({selector})"
)
ERROR_NO_FIELD: Final[str] = (
    "the rule compares with {path} in the subject's --describe, which {why}"
)
ERROR_NOT_STARTED: Final[str] = "subject could not be started: {error}"
ERROR_REFUSED: Final[str] = (
    "the subject refused the probe as a usage error (exit 2), so the rule "
    "never reached {command}, which --describe lists"
)


class Unbound(ValueError):
    """A placeholder the subject gives no value for."""


@dataclass(frozen=True)
class Case:
    """One invocation a rule makes, with its placeholders filled.

    Attributes:
        argv: The arguments after the subject.
        expect: The expectations, bound.
        command: The command chosen from `--describe`; empty when the
            rule names its own argv.
    """

    argv: list[str]
    expect: dict
    command: str = ""

    def expects_success(self) -> bool:
        """Whether the rule asks this invocation to exit 0.

        Returns:
            True when the expectations hold `exit_code: {eq: 0}`.
        """
        return self.expect.get(KEY_EXIT_CODE) == {OP_EQ: 0}


@dataclass(frozen=True)
class Judged:
    """What one case found.

    Attributes:
        violations: One per expectation the invocation did not meet.
        reached: False when the invocation never reached what the rule
            examines: the subject would not start, or refused the probe
            itself as a usage error.
    """

    violations: list[Violation]
    reached: bool = True


def _describe_value(subject: CliSubject, path: str) -> str:
    """A value from the subject's `--describe`, as text.

    Args:
        subject: The subject.
        path: The dotted path.

    Returns:
        The value.

    Raises:
        Unbound: When there is no document, or nothing at the path.
    """
    reading = subject.describe()
    if reading.document is None:
        raise Unbound(ERROR_NO_FIELD.format(path=path, why=reading.problem))
    value = scalar_at(reading.document.as_written(), path)
    if value is None:
        raise Unbound(ERROR_NO_FIELD.format(path=path, why="holds no value there"))
    return value


def _fill(text: str, subject: CliSubject, command: str, *, pattern: bool) -> str:
    """Put a case's values into one string of a rule.

    Args:
        text: The string.
        subject: The subject, for `{describe:...}`.
        command: The chosen command, or empty.
        pattern: Whether the string is a regular expression, so the
            values go in escaped.

    Returns:
        The string, filled.
    """
    quote: Callable[[str], str] = re.escape if pattern else str
    text = text.replace(COMMAND_TOKEN, quote(command))
    return DESCRIBE_FIELD.sub(
        lambda found: quote(_describe_value(subject, found.group(1))), text
    )


def _bind_expect(expect: dict, subject: CliSubject, command: str) -> dict:
    """The expectations with a case's values in them.

    Args:
        expect: The rule's expectations.
        subject: The subject.
        command: The chosen command, or empty.

    Returns:
        The bound expectations.
    """
    bound: dict = {}
    for key, value in expect.items():
        if key in PATTERN_KEYS:
            bound[key] = [_fill(item, subject, command, pattern=True) for item in value]
        elif key == KEY_STDOUT_JSON:
            bound[key] = {
                path: _bind_field(op_value, subject, command)
                for path, op_value in value.items()
            }
        else:
            bound[key] = value
    return bound


def _bind_field(expectation: dict, subject: CliSubject, command: str) -> dict:
    """One dotted-path expectation with a case's values in it.

    Args:
        expectation: `{op: wanted}`.
        subject: The subject.
        command: The chosen command, or empty.

    Returns:
        The bound expectation.
    """
    ((op, wanted),) = expectation.items()
    if op == OP_MATCHES and isinstance(wanted, str):
        return {op: _fill(wanted, subject, command, pattern=True)}
    if op in (OP_EQ, OP_NE) and isinstance(wanted, str):
        return {op: _fill(wanted, subject, command, pattern=False)}
    if op == OP_IN:
        items: list = []
        for item in wanted:
            if item == DECLARED_CODES_TOKEN:
                items.extend(subject.own_codes())
            elif isinstance(item, str):
                items.append(_fill(item, subject, command, pattern=False))
            else:
                items.append(item)
        return {op: items}
    return expectation


def _bind_argv(argv: list[str], command: str, surface: list[str]) -> list[str]:
    """The arguments with a case's command and removed surface in them.

    Args:
        argv: The rule's arguments.
        command: The chosen command, or empty.
        surface: The removed surface's argv, or empty.

    Returns:
        The bound arguments.
    """
    bound: list[str] = []
    for item in argv:
        if item == REMOVED_SURFACE_TOKEN:
            bound.extend(surface)
        else:
            bound.append(item.replace(COMMAND_TOKEN, command))
    return bound


def _judge(
    definition: CheckDefinition, ran: Ran, expect: dict, location: str
) -> list[Violation]:
    """One violation per expectation an invocation did not meet.

    Args:
        definition: The check being evaluated.
        ran: What the subject did.
        expect: The bound expectations.
        location: Where a violation points.

    Returns:
        The violations; empty when every expectation holds.
    """
    violations: list[Violation] = []

    def violation(message: str) -> None:
        violations.append(Violation.for_check(definition, message, location=location))

    if KEY_EXIT_CODE in expect:
        ((op, wanted),) = expect[KEY_EXIT_CODE].items()
        holds = ran.returncode == wanted if op == OP_EQ else ran.returncode != wanted
        if not holds:
            violation(f"exit code: expected {op} {wanted}, got {ran.returncode}")
    if KEY_STDOUT_JSON in expect:
        try:
            document: JsonValue = json.loads(ran.stdout)
        except ValueError:
            violation(
                "stdout is not JSON, but the rule asserts envelope "
                f"fields (stdout starts: {ran.stdout[:60]!r})"
            )
        else:
            violations.extend(
                field_violations(
                    definition, document, expect[KEY_STDOUT_JSON], location
                )
            )
    for pattern in expect.get(KEY_STDOUT_MATCHES, []):
        if re.search(pattern, ran.stdout) is None:
            violation(f"stdout does not match {pattern!r}")
    for pattern in expect.get(KEY_STDERR_MATCHES, []):
        if re.search(pattern, ran.stderr) is None:
            violation(f"stderr does not match {pattern!r}")
    for pattern in expect.get(KEY_STDERR_NOT_MATCHES, []):
        if re.search(pattern, ran.stderr) is not None:
            violation(f"stderr matches forbidden {pattern!r}")
    for pattern in expect.get(KEY_STDOUT_NOT_MATCHES, []):
        if re.search(pattern, ran.stdout) is not None:
            violation(f"stdout matches forbidden {pattern!r}")
    return violations


def _run_case(
    definition: CheckDefinition, subject: CliSubject, case: Case, stdin: str
) -> Judged:
    """Invoke the subject for one case and judge it.

    Args:
        definition: The check being evaluated.
        subject: The subject.
        case: The bound case.
        stdin: Text for the subject's stdin.

    Returns:
        The violations. A subject that times out is a single violation:
        the check examined the CLI and the CLI did not answer. One that
        cannot be started, or that answers a command `--describe` lists
        with a usage error where the rule asks for exit 0, was never
        reached, and the case says so.
    """
    location = " ".join(case.argv)

    def unreached(message: str) -> Judged:
        """A case that never reached what the rule examines.

        Args:
            message: What stopped it.

        Returns:
            The case's finding.
        """
        violation = Violation.for_check(definition, message, location=location)
        return Judged([violation], reached=False)

    try:
        ran = subject.run(case.argv, stdin)
    except OSError as error:
        return unreached(ERROR_NOT_STARTED.format(error=error))
    except subprocess.TimeoutExpired as error:
        message = f"subject did not answer: {error}"
        return Judged([Violation.for_check(definition, message, location=location)])
    refused = ran.returncode == EXIT_USAGE and case.expects_success()
    if refused and case.command:
        return unreached(ERROR_REFUSED.format(command=case.command))
    return Judged(_judge(definition, ran, case.expect, location))


def invoke(
    definition: CheckDefinition,
    *,
    argv: list[str],
    expect: dict,
    stdin: str = "",
    subject: CliSubject | None = None,
    command: CommandSelector | None = None,
    each: bool = False,
) -> CheckOutcome:
    """Run the subject for each case a rule makes and assert the expectations.

    Args:
        definition: The check being evaluated.
        argv: Arguments after the subject, placeholders allowed.
        expect: The validated expectation block, placeholders allowed.
        stdin: Text written to the subject's stdin.
        subject: The program under judgement; the family's configured
            one when None.
        command: Which commands of the subject's `--describe` the rule
            wants, when it names none itself.
        each: Run once per admitted command rather than for the first.

    Returns:
        Pass; one violation per failed expectation in any case; or, when
        the rule calls removed surfaces and the release removed none, not
        applicable (MIRI-CLI-033 is conditional). A rule that could not
        run on the subject (no subject, no `--describe` to choose its
        command from, no such command, or every failing case unreached)
        fails as `could_not_run`.
    """
    subject = subject or CliSubject.configured(definition.target)
    if not subject.argv:
        return CheckOutcome.could_not_run(
            definition,
            [
                Violation.for_check(
                    definition, ERROR_NO_SUBJECT, location=definition.target
                )
            ],
        )
    commands = [""]
    if command is not None:
        names, problem = subject.commands(command)
        message = (
            ERROR_NO_DESCRIBE.format(problem=problem)
            if problem
            else ERROR_NO_COMMAND.format(selector=command.said())
            if not names
            else ""
        )
        if message:
            return CheckOutcome.could_not_run(
                definition,
                [Violation.for_check(definition, message, location=" ".join(argv))],
            )
        commands = names if each else names[:1]
    surfaces: list[list[str]] = [[]]
    if REMOVED_SURFACE_TOKEN in argv:
        surfaces = subject.removed_surfaces()
        if not surfaces:
            return CheckOutcome.skipped(definition, SkipReason.CONDITION_NOT_APPLICABLE)
    try:
        cases = [
            Case(
                argv=_bind_argv(argv, name, surface),
                expect=_bind_expect(expect, subject, name),
                command=name,
            )
            for name in commands
            for surface in surfaces
        ]
    except Unbound as unbound:
        return CheckOutcome.failed(
            definition,
            [Violation.for_check(definition, str(unbound), location=" ".join(argv))],
        )
    with ThreadPoolExecutor(max_workers=PARALLEL_RUNS) as pool:
        found = list(
            pool.map(lambda case: _run_case(definition, subject, case, stdin), cases)
        )
    violations = [violation for judged in found for violation in judged.violations]
    if not violations:
        return CheckOutcome.passed(definition)
    if not any(judged.reached for judged in found if judged.violations):
        return CheckOutcome.could_not_run(definition, violations)
    return CheckOutcome.failed(definition, violations)
