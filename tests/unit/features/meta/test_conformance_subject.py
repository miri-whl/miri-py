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

import miri_py
from miri_framework.cli.output import ErrorCode
from miri_framework.operators.cli_declarations import (
    STANDARD_CODES,
    Declarations,
    declarations_schema,
    load_declarations,
)
from miri_framework.operators.cli_subject import CliSubject
from miri_py.constants.errors import ExitCode
from miri_py.core.deprecations import REMOVALS
from miri_py.core.service import ServiceError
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

    def test_the_codes_are_miris_own(self, declared: Declarations) -> None:
        """Every code miri raises that the standard lacks, and no other.

        A code renamed to a standard one (USAGE_ERROR became VALIDATION in
        J2) goes out under the standard name, so it is not declared.
        """
        own = [
            code.value
            for code in ErrorCode
            if code.value not in STANDARD_CODES and code.standard_name() is code
        ]

        assert declared.codes() == own

    def test_retryable_matches_the_code(self, declared: Declarations) -> None:
        """What the file says about retrying is what the envelope says."""
        for entry in declared.error_codes:
            assert entry.retryable is ErrorCode(entry.code).is_retryable(), entry.code

    def test_every_code_has_a_meaning(self, declared: Declarations) -> None:
        """An agent reading the file learns what each code says."""
        assert all(entry.meaning for entry in declared.error_codes)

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

        def run(family: str, subject: CliSubject) -> list:
            seen.append(subject)
            return []

        monkeypatch.setattr(conformance_service, "run_family_checks", run)
        monkeypatch.setattr(conformance_service, "build_report", lambda *a, **k: None)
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
