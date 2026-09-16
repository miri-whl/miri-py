"""cli.* operators: the family's own command-line contract, executed.

The `cli` check family is behavioural: each check states what an
invocation of the subject must do — exit codes, the machine envelope on
stdout, what raw output may never contain. A rule supplies argv and
expectations; the subject argv comes from configuration, so the same
rule file drives any product that wires itself in.
"""

from __future__ import annotations

import json
import re
import subprocess
from typing import Final

from ..config import current
from ..engine.findings import CheckOutcome, Violation
from ..engine.models import CheckDefinition
from ..json_types import JsonValue

#: One CLI invocation must finish well inside this.
INVOKE_TIMEOUT_SECONDS: Final[float] = 60.0

KEY_EXIT_CODE: Final[str] = "exit_code"
KEY_STDOUT_JSON: Final[str] = "stdout_json"
KEY_STDOUT_MATCHES: Final[str] = "stdout_matches"
KEY_STDOUT_NOT_MATCHES: Final[str] = "stdout_not_matches"
KEY_STDERR_MATCHES: Final[str] = "stderr_matches"
KEY_STDERR_NOT_MATCHES: Final[str] = "stderr_not_matches"
OP_EQ: Final[str] = "eq"
OP_NE: Final[str] = "ne"
OP_IN: Final[str] = "in"
OP_EXISTS: Final[str] = "exists"
OP_MATCHES: Final[str] = "matches"

#: Marks a dotted path that resolved to nothing, distinct from None.
_ABSENT: Final[object] = object()


def _dig(document: JsonValue, dotted: str) -> object:
    """The value at a dotted path, or the absent sentinel.

    Args:
        document: The parsed stdout envelope.
        dotted: A path like ``error.code``.

    Returns:
        The value, or ``_ABSENT`` when any step is missing.
    """
    node: object = document
    for part in dotted.split("."):
        if not isinstance(node, dict) or part not in node:
            return _ABSENT
        node = node[part]
    return node


def _field_violations(
    definition: CheckDefinition,
    document: JsonValue,
    expectations: dict,
    location: str,
) -> list[Violation]:
    """One violation per stdout_json expectation that does not hold."""
    violations = []
    for dotted, expectation in expectations.items():
        actual = _dig(document, dotted)
        ((op, wanted),) = expectation.items()
        holds = (
            (op == OP_EQ and actual is not _ABSENT and actual == wanted)
            or (op == OP_NE and actual != wanted)
            or (op == OP_IN and actual in wanted)
            or (op == OP_EXISTS and (actual is not _ABSENT) is wanted)
            or (
                op == OP_MATCHES
                and isinstance(actual, str)
                and re.search(wanted, actual) is not None
            )
        )
        if not holds:
            shown = "<absent>" if actual is _ABSENT else repr(actual)
            violations.append(
                Violation.for_check(
                    definition,
                    f"{dotted}: expected {op} {wanted!r}, got {shown}",
                    location=location,
                )
            )
    return violations


def invoke(
    definition: CheckDefinition,
    *,
    argv: list[str],
    expect: dict,
) -> CheckOutcome:
    """Run the configured subject once and assert the expectations.

    Args:
        definition: The check being evaluated.
        argv: Arguments appended to the configured subject command.
        expect: The validated expectation block.

    Returns:
        Pass, or one violation per failed expectation. A subject that
        cannot be launched, or that times out, is a single violation —
        the check examined the CLI and the CLI did not answer.
    """
    subject = list(current().family_config(definition.target).subject)
    if not subject:
        return CheckOutcome.failed(
            definition,
            [
                Violation.for_check(
                    definition,
                    "no subject configured for this family - miri.yaml "
                    "must declare families.<family>.subject",
                    location=definition.target,
                )
            ],
        )
    command = subject + argv
    location = " ".join(argv)
    try:
        completed = subprocess.run(
            command,
            capture_output=True,
            text=True,
            timeout=INVOKE_TIMEOUT_SECONDS,
        )
    except (OSError, subprocess.TimeoutExpired) as error:
        return CheckOutcome.failed(
            definition,
            [
                Violation.for_check(
                    definition,
                    f"subject did not answer: {error}",
                    location=location,
                )
            ],
        )

    violations: list[Violation] = []
    if KEY_EXIT_CODE in expect:
        ((op, wanted),) = expect[KEY_EXIT_CODE].items()
        holds = (
            completed.returncode == wanted
            if op == OP_EQ
            else completed.returncode != wanted
        )
        if not holds:
            violations.append(
                Violation.for_check(
                    definition,
                    f"exit code: expected {op} {wanted}, got "
                    f"{completed.returncode}",
                    location=location,
                )
            )
    if KEY_STDOUT_JSON in expect:
        try:
            document: JsonValue = json.loads(completed.stdout)
        except ValueError:
            violations.append(
                Violation.for_check(
                    definition,
                    "stdout is not JSON, but the rule asserts envelope "
                    f"fields (stdout starts: {completed.stdout[:60]!r})",
                    location=location,
                )
            )
        else:
            violations.extend(
                _field_violations(
                    definition, document, expect[KEY_STDOUT_JSON], location
                )
            )
    for pattern in expect.get(KEY_STDOUT_MATCHES, []):
        if re.search(pattern, completed.stdout) is None:
            violations.append(
                Violation.for_check(
                    definition,
                    f"stdout does not match {pattern!r}",
                    location=location,
                )
            )
    for pattern in expect.get(KEY_STDERR_MATCHES, []):
        if re.search(pattern, completed.stderr) is None:
            violations.append(
                Violation.for_check(
                    definition,
                    f"stderr does not match {pattern!r}",
                    location=location,
                )
            )
    for pattern in expect.get(KEY_STDERR_NOT_MATCHES, []):
        if re.search(pattern, completed.stderr) is not None:
            violations.append(
                Violation.for_check(
                    definition,
                    f"stderr matches forbidden {pattern!r}",
                    location=location,
                )
            )
    for pattern in expect.get(KEY_STDOUT_NOT_MATCHES, []):
        if re.search(pattern, completed.stdout) is not None:
            violations.append(
                Violation.for_check(
                    definition,
                    f"stdout matches forbidden {pattern!r}",
                    location=location,
                )
            )

    if violations:
        return CheckOutcome.failed(definition, violations)
    return CheckOutcome.passed(definition)
