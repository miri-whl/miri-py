"""`miri conformance --subject`: judging a CLI other than miri.

The service refuses what it can't judge before it runs anything, and
miri's own `miri-cli.json`, which MIRI-CLI-033 reads, says what the code
says: the error codes miri adds to the standard's, and the surfaces it
removed.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import jsonschema
import pytest
from click.testing import CliRunner

import miri_py
from miri_framework.cli.conformance import (
    CLI_CORE_CHECKS,
    CodeSource,
    ConformanceProfile,
    build_report,
)
from miri_framework.cli.output import ErrorCode
from miri_framework.engine.findings import CheckOutcome
from miri_framework.operators.cli_declarations import (
    Declarations,
    declarations_schema,
    load_declarations,
)
from miri_framework.operators.cli_subject import CliSubject
from miri_py.app.cli import miri
from miri_py.constants.errors import ExitCode
from miri_py.core.deprecations import REMOVALS
from miri_py.core.service import ServiceError
from miri_py.features.meta.cli import conformance as conformance_command
from miri_py.features.meta.service import conformance as conformance_service
from miri_py.features.meta.service.conformance import (
    DrivableFamily,
    run_conformance,
)

pytestmark = pytest.mark.unit

MIRI_DECLARATIONS = Path(miri_py.__file__).parent / "miri-cli.json"


class TestRefusals:
    """What the service won't judge is a usage error, raised before any run."""

    @pytest.mark.parametrize(
        "family", [DrivableFamily.SURFACE, DrivableFamily.CONSUMER]
    )
    def test_a_subject_for_another_family(self, family: DrivableFamily) -> None:
        """Only the cli family judges a program it is handed."""
        with pytest.raises(ServiceError) as raised:
            run_conformance(family, subject=[sys.executable])

        assert raised.value.code is ErrorCode.VALIDATION
        assert raised.value.exit_code == ExitCode.INVALID_USAGE

    def test_declarations_for_another_family(self) -> None:
        """A declarations file means nothing to the MCP families."""
        with pytest.raises(ServiceError, match="cli family only"):
            run_conformance(DrivableFamily.SURFACE, declarations=MIRI_DECLARATIONS)

    def test_a_program_that_does_not_exist(self, tmp_path: Path) -> None:
        """A subject not on PATH and not a file is named back."""
        missing = str(tmp_path / "no-such-cli")

        with pytest.raises(ServiceError, match="no-such-cli"):
            run_conformance(subject=[missing])

    def test_a_bad_declarations_file(self, tmp_path: Path) -> None:
        """A declarations file that breaks the format is a usage error."""
        path = tmp_path / "miri-cli.json"
        path.write_text(json.dumps({"error_codes": [{"code": "VALIDATION"}]}))

        with pytest.raises(ServiceError) as raised:
            run_conformance(subject=[sys.executable], declarations=path)

        assert raised.value.code is ErrorCode.VALIDATION
        assert "standard's five codes" in raised.value.message


class TestMiriDeclares:
    """miri's miri-cli.json is the code's own account of itself."""

    @pytest.fixture(scope="class")
    def declared(self) -> Declarations:
        """The shipped file, read the way a run reads it."""
        return load_declarations(MIRI_DECLARATIONS)

    def test_the_file_holds_the_schema(self) -> None:
        """miri-cli-v1.json accepts miri's own file."""
        document = json.loads(MIRI_DECLARATIONS.read_text())

        jsonschema.Draft202012Validator(declarations_schema()).validate(document)

    def test_it_leaves_the_codes_to_describe(self, declared: Declarations) -> None:
        """miri's --describe is describe-v2 and lists each command's codes.

        The judge reads a v2 subject's codes there, so a copy in the file
        could only drift (tests/unit/cli/test_command_error_codes.py holds
        the list to the code).
        """
        assert declared.codes() == []

    def test_the_removals_are_the_record(self, declared: Declarations) -> None:
        """The removed surfaces are REMOVALS, less what came back."""
        removed = [
            (removal.surface.split(), removal.removed_in)
            for removal in REMOVALS
            if not removal.reintroduced_in
        ]

        assert [
            (surface.argv, surface.removed_in) for surface in declared.removed_surfaces
        ] == removed


class TestWhatTheRunIsGiven:
    """--previous and --network reach the subject every rule receives."""

    @pytest.fixture
    def judged(self, monkeypatch: pytest.MonkeyPatch) -> list[CliSubject]:
        """Capture the subject the service hands the runner, and run nothing.

        Args:
            monkeypatch: pytest's patcher.

        Returns:
            The subjects the runner was given.
        """
        seen: list[CliSubject] = []

        def run(
            family: str, subject: CliSubject, only: frozenset[str] | None = None
        ) -> list[CheckOutcome]:
            """Record the subject, and run nothing.

            Args:
                family: The family.
                subject: The subject.
                only: The profile's checks.

            Returns:
                No outcomes.
            """
            seen.append(subject)
            return []

        monkeypatch.setattr(conformance_service, "run_family_checks", run)
        monkeypatch.setattr(conformance_service, "build_report", lambda *a, **k: None)
        monkeypatch.setattr(conformance_service, "_accepted", lambda judged: None)
        return seen

    def test_a_saved_describe_is_the_previous_release(
        self, tmp_path: Path, judged: list[CliSubject]
    ) -> None:
        """The file is read once, into the subject, with the network flag."""
        saved = tmp_path / "describe-0.12.0.json"
        saved.write_text(
            json.dumps({"schema_version": "1", "commands": [{"name": "old"}]}),
            encoding="utf-8",
        )

        run_conformance(previous=saved, network=True)

        (subject,) = judged
        assert subject.previous is not None
        assert [c.name for c in subject.previous.commands] == ["old"]
        assert subject.network
        assert subject.argv  # miri itself, as configured

    def test_without_them_the_run_has_neither(self, judged: list[CliSubject]) -> None:
        """The default run has no previous release and no network of its own."""
        run_conformance()

        (subject,) = judged
        assert subject.previous is None
        assert not subject.network

    @pytest.mark.parametrize(
        "text", ["not json", json.dumps({"commands": []})], ids=["text", "empty"]
    )
    def test_a_file_that_is_not_a_describe(self, tmp_path: Path, text: str) -> None:
        """Refused as a usage error before anything runs."""
        saved = tmp_path / "previous.json"
        saved.write_text(text, encoding="utf-8")

        with pytest.raises(ServiceError, match="--previous") as raised:
            run_conformance(previous=saved)

        assert raised.value.code is ErrorCode.VALIDATION


class TestTheProfile:
    """--profile core runs the Core checks only, and only for the cli family."""

    @pytest.mark.parametrize(
        "family", [DrivableFamily.SURFACE, DrivableFamily.CONSUMER]
    )
    def test_core_for_another_family(self, family: DrivableFamily) -> None:
        """Only the cli checklist names a Core."""
        with pytest.raises(ServiceError, match="no Core profile") as raised:
            run_conformance(family, profile=ConformanceProfile.CORE)

        assert raised.value.exit_code == ExitCode.INVALID_USAGE

    def test_the_runner_is_handed_the_core_checks(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """Nothing outside Core runs, so check-update and changelog aren't called."""
        handed: list[frozenset[str] | None] = []

        def run(
            family: str, subject: CliSubject, only: frozenset[str] | None = None
        ) -> list[CheckOutcome]:
            """Record what the runner was told to run.

            Args:
                family: The family.
                subject: The subject.
                only: The profile's checks.

            Returns:
                No outcomes.
            """
            handed.append(only)
            return []

        monkeypatch.setattr(conformance_service, "run_family_checks", run)
        monkeypatch.setattr(conformance_service, "_accepted", lambda judged: None)

        report = run_conformance(profile=ConformanceProfile.CORE)

        assert handed == [CLI_CORE_CHECKS]
        assert report.profile is ConformanceProfile.CORE


class TestAcceptedCodes:
    """The report says which codes it accepted, and where it read them."""

    def test_a_describe_v2_subject_lists_its_own(self) -> None:
        """miri's --describe is v2, so its codes come from there."""
        subject = CliSubject.configured(DrivableFamily.CLI.value)

        accepted = conformance_service._accepted(subject)

        assert accepted.source is CodeSource.DESCRIBE
        assert accepted.path is None
        assert accepted.codes == subject.describe().error_codes()

    def test_a_describe_v1_subject_names_its_file(self, tmp_path: Path) -> None:
        """A v1 subject's codes come from miri-cli.json, with the file's path."""
        program = tmp_path / "tool.py"
        program.write_text(
            "import json\n"
            "print(json.dumps({'schema_version': '1', 'commands': [{'name': 'x'}]}))\n"
        )
        path = tmp_path / "miri-cli.json"
        path.write_text(json.dumps({"error_codes": [{"code": "GONE"}]}))
        subject = CliSubject(
            (sys.executable, str(program)), load_declarations(path), declared_in=path
        )

        accepted = conformance_service._accepted(subject)

        assert accepted.source is CodeSource.DECLARATIONS
        assert accepted.path == str(path)
        assert accepted.codes == ["GONE"]


class TestTheExitCode:
    """--fail-on-undetermined lets the exit code alone carry the gate."""

    @pytest.fixture
    def undetermined(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """Make every run answer with a report that withholds its verdict.

        Args:
            monkeypatch: pytest's patcher.
        """
        report = build_report(DrivableFamily.CLI.value, [])
        assert report.is_undetermined()
        monkeypatch.setattr(
            conformance_command, "run_conformance", lambda *a, **k: report
        )

    @pytest.mark.parametrize(
        ("argv", "exit_code"),
        [
            (["conformance"], ExitCode.SUCCESS),
            (["conformance", "--fail-on-undetermined"], ExitCode.GENERAL_ERROR),
            (
                ["--json", "conformance", "--fail-on-undetermined"],
                ExitCode.GENERAL_ERROR,
            ),
        ],
        ids=["default", "gated", "gated-json"],
    )
    def test_an_undetermined_grade(
        self, undetermined: None, argv: list[str], exit_code: ExitCode
    ) -> None:
        """No check failed, and a MUST went unjudged."""
        result = CliRunner(mix_stderr=False).invoke(miri, argv)

        assert result.exit_code == exit_code, result.output
