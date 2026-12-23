"""miri's errors speak the MIRI Standard's error envelope.

The standard names five codes every artifact raises where their meaning
applies (`standards/error-envelope.md` §4), and six of miri's older codes
covered those situations under other names. They are published under the
standard names now, with the old name as `legacy_code` for one minor
release (§7), and two answers that broke the envelope's rules are fixed:
a `--since` that is not a version was answered `ok: true`, and a usage
error under `--json` printed rich-click's usage panel on stdout ahead of
the JSON document.

The schema these tests validate against is a copy of the standard's
`schemas/error-envelope-v1.json` at commit `44155d1` (branch
`release/0.10.0`), kept in `tests/fixtures/standard/` until a standard
release ships it. Its `standard_code` enum is where the five come from
here, so no list of them is restated.
"""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path
from typing import Any, Final

import jsonschema
import pytest
from click.testing import CliRunner

from miri_framework.cli.output import (
    RENAMED_TO_STANDARD,
    ErrorCode,
    MachineError,
    build_error_envelope,
)
from miri_py.app.cli import miri
from miri_py.core.service import ServiceError
from miri_py.features.meta.service.changelog import changelog

ROOT: Final[Path] = Path(__file__).resolve().parents[3]
SCHEMA_PATH: Final[Path] = (
    ROOT / "tests" / "fixtures" / "standard" / "error-envelope-v1.json"
)
#: The standard code no miri surface can raise: nothing in miri takes
#: credentials (README, error codes).
NEVER_RAISED: Final[frozenset[str]] = frozenset({"AUTH"})
USAGE_EXIT: Final[int] = 2


def _schema() -> dict[str, Any]:
    """The standard's error-envelope schema, as vendored for these tests.

    Returns:
        The parsed schema document.
    """
    return json.loads(SCHEMA_PATH.read_text(encoding="utf-8"))


def _standard_codes() -> frozenset[str]:
    """The five codes of §4, read from the schema rather than restated.

    Returns:
        The values of the schema's `standard_code` enum.
    """
    return frozenset(_schema()["definitions"]["standard_code"]["enum"])


def _published(code: ErrorCode, legacy: ErrorCode | None = None) -> dict[str, Any]:
    """The error object a caller receives for a failure with this code.

    Args:
        code: The code the failure was raised with.
        legacy: The legacy name the raising site gave, if any.

    Returns:
        The wire form of the error object.
    """
    error = MachineError(code=code, legacy_code=legacy, retryable=code.is_retryable())
    return error.to_wire()


@pytest.mark.unit
class TestTheRenameTable:
    """Each renamed code is published as a standard one, and says what it was."""

    def test_every_rename_lands_on_a_standard_code(self) -> None:
        """A rename to anything else would be a tool code wearing a new name."""
        targets = {target.value for target in RENAMED_TO_STANDARD.values()}
        assert targets <= _standard_codes()

    def test_miri_can_raise_every_standard_code_it_has_a_use_for(self) -> None:
        """The four that apply are members, so a site can raise them directly."""
        members = {code.value for code in ErrorCode}
        assert _standard_codes() - NEVER_RAISED <= members

    @pytest.mark.parametrize("old", list(RENAMED_TO_STANDARD))
    def test_a_renamed_code_is_published_with_its_old_name(
        self, old: ErrorCode
    ) -> None:
        """A caller branching on the old name finds it as legacy_code (§7)."""
        published = _published(old)

        assert published["code"] == RENAMED_TO_STANDARD[old].value
        assert published["legacy_code"] == old.value

    @pytest.mark.parametrize("old", list(RENAMED_TO_STANDARD))
    def test_retryable_follows_the_standard_code(self, old: ErrorCode) -> None:
        """A rename never changes whether trying again can help."""
        assert old.is_retryable() is RENAMED_TO_STANDARD[old].is_retryable()

    def test_a_standard_or_own_code_carries_no_legacy_name(self) -> None:
        """legacy_code is for a rename only; anything else would mislead."""
        for code in ErrorCode:
            if code in RENAMED_TO_STANDARD:
                continue
            assert "legacy_code" not in _published(code), code

    def test_a_site_can_name_the_legacy_code_itself(self) -> None:
        """One old code split two ways, so a site names its own old name."""
        published = _published(ErrorCode.VALIDATION, ErrorCode.VALIDATION_ERROR)

        assert published["code"] == ErrorCode.VALIDATION.value
        assert published["legacy_code"] == ErrorCode.VALIDATION_ERROR.value


@pytest.mark.unit
class TestTheEnvelopeValidates:
    """Every failure miri publishes is a valid error-envelope-v1 document."""

    @pytest.mark.parametrize("code", list(ErrorCode))
    def test_every_code_yields_a_valid_envelope(self, code: ErrorCode) -> None:
        """The schema checks the shape, the code's pattern and legacy_code's."""
        error = MachineError(
            code=code, message="m", retryable=code.is_retryable(), suggestions=["s"]
        )

        jsonschema.validate(build_error_envelope(error), _schema())


@pytest.mark.unit
class TestAnInvalidSinceIsRefused:
    """A defined code carries an obligation to raise it (§4)."""

    def test_the_service_raises_validation(self) -> None:
        """Comparing a non-version as text answered a delta that was not one."""
        with pytest.raises(ServiceError) as raised:
            changelog("not-a-version")

        assert raised.value.code is ErrorCode.VALIDATION
        assert raised.value.legacy_code is None

    def test_the_command_answers_ok_false(self) -> None:
        """The machine channel says so, and the exit status is a usage error."""
        result = CliRunner().invoke(
            miri, ["--json", "changelog", "--since", "not-a-version"]
        )

        document = json.loads(result.stdout)
        assert result.exit_code == USAGE_EXIT
        assert document["ok"] is False
        assert document["error"]["code"] == ErrorCode.VALIDATION.value

    def test_a_real_version_still_filters(self) -> None:
        """The refusal is for malformed input only."""
        assert changelog("0.11.0").releases


@pytest.mark.unit
@pytest.mark.cli
class TestAUsageErrorLeavesOneDocument:
    """Under --json, stdout holds the envelope and nothing else.

    In process, rich-click, which `build` used until 0.14.0, bound its
    console to the stdout it found at import, so a test using capsys never
    saw the usage panel that a real run printed ahead of the JSON. This
    runs miri as a process, as an agent does.
    """

    def test_stdout_is_exactly_the_envelope(self) -> None:
        """The usage panel goes to stderr, where a person reads it."""
        result = subprocess.run(
            [sys.executable, "-m", "miri_py", "--json", "build", "--dry-run", "X"],
            capture_output=True,
            text=True,
            check=False,
        )

        document = json.loads(result.stdout)
        assert result.returncode == USAGE_EXIT
        assert document["error"]["code"] == ErrorCode.VALIDATION.value
        assert document["error"]["legacy_code"] == ErrorCode.USAGE_ERROR.value
        assert "Usage" in result.stderr
