"""The cli family's native rules, against subjects that print a set document.

Each subject here is a one-line program that prints a `--describe`
document, so a test states exactly what the rule reads.
"""

from __future__ import annotations

import json
import sys

import pytest

from miri_framework.cli_checks import check_model_use_declared
from miri_framework.engine.families import CheckTarget, checks_for
from miri_framework.engine.findings import OutcomeStatus, SkipReason
from miri_framework.operators.cli_subject import CliSubject


def printing(document: dict) -> CliSubject:
    """A subject whose `--describe` is the given document.

    Args:
        document: What it prints.

    Returns:
        The subject.
    """
    return CliSubject((sys.executable, "-c", f"print({json.dumps(document)!r})"))


def v2(*commands: dict) -> dict:
    """A describe-v2 document with these commands.

    Args:
        commands: The command entries.

    Returns:
        The document.
    """
    return {"schema_version": "2", "commands": list(commands)}


@pytest.mark.unit
class TestModelUseDeclared:
    """MIRI-CLIX-001: on describe-v2, every command says whether it calls a model."""

    DEFINITION = checks_for(CheckTarget.CLI).get("MIRI-CLIX-001")

    def test_v1_is_excluded_with_the_reason(self) -> None:
        """A v1 document has no field for it, so the check does not apply."""
        subject = printing({"schema_version": "1", "commands": [{"name": "list"}]})

        outcome = check_model_use_declared(subject, self.DEFINITION)

        assert outcome.skip_reason is SkipReason.CONDITION_NOT_APPLICABLE
        assert "describe-v2" in outcome.detail()

    def test_every_command_declaring_passes(self) -> None:
        """False is a declaration, as much as true is."""
        subject = printing(
            v2(
                {"name": "list", "uses_model": False},
                {"name": "ask", "uses_model": True},
            )
        )

        outcome = check_model_use_declared(subject, self.DEFINITION)

        assert outcome.status is OutcomeStatus.PASSED

    def test_an_absent_declaration_fails_and_names_the_command(self) -> None:
        """Absent is not false: the subcommand that says nothing is named."""
        subject = printing(
            v2(
                {
                    "name": "db",
                    "uses_model": False,
                    "subcommands": [{"name": "migrate"}],
                },
            )
        )

        outcome = check_model_use_declared(subject, self.DEFINITION)

        assert outcome.status is OutcomeStatus.FAILED
        assert [v.location for v in outcome.violations] == ["db migrate"]

    def test_schema_names_v2_without_a_version(self) -> None:
        """`$schema` decides before `schema_version` does."""
        subject = printing(
            {
                "$schema": "https://miri-whl.github.io/schemas/describe-v2.json",
                "schema_version": "1",
                "commands": [{"name": "list"}],
            }
        )

        outcome = check_model_use_declared(subject, self.DEFINITION)

        assert outcome.status is OutcomeStatus.FAILED

    def test_an_unusable_describe_fails(self) -> None:
        """No document, no verdict on its contents: a failure that says why."""
        subject = CliSubject((sys.executable, "-c", "import sys; sys.exit(4)"))

        outcome = check_model_use_declared(subject, self.DEFINITION)

        assert outcome.status is OutcomeStatus.FAILED
        assert "exited 4" in outcome.violations[0].message
