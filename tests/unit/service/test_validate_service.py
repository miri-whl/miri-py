"""The validation service, and what `miri validate --json` does when it fails.

Before the service layer, a validator that raised under `--json` printed
one red prose line to stdout and exited 1: stdout was not JSON and held no
error envelope. The failure is now a `ServiceError`, and the command
publishes it as the envelope.
"""

import json
from pathlib import Path
from unittest.mock import patch

import pytest
from click.testing import CliRunner

from miri_framework.cli.output import ErrorCode
from miri_py.cli.main import miri
from miri_py.features.validate.service.validate import (
    ValidationScope,
    run_validation,
    validate_project,
)
from miri_py.service.core import ServiceError

VALIDATOR = "miri_py.features.validate.service.validate.MiriValidator"


class TestRunValidation:
    """A validator that raises is a VALIDATION_ERROR, cause attached."""

    def test_a_raising_validator_is_a_service_error(self, tmp_path: Path) -> None:
        """The validator's exception becomes VALIDATION_ERROR.

        Args:
            tmp_path: A project directory to validate.
        """
        with patch(VALIDATOR) as validator:
            validator.return_value.validate_project.side_effect = RuntimeError("boom")

            with pytest.raises(ServiceError) as raised:
                run_validation(tmp_path)

        assert raised.value.code is ErrorCode.VALIDATION_ERROR
        assert isinstance(raised.value.__cause__, RuntimeError)

    def test_the_payload_names_its_scope(self, tmp_path: Path) -> None:
        """`validate_project` publishes the scope's label.

        Args:
            tmp_path: An empty project directory, which fails validation.
        """
        payload = validate_project(tmp_path, scope=ValidationScope.SCHEMAS)

        assert payload.command == "validate"
        assert payload.scope == ValidationScope.SCHEMAS.label


class TestTheCommandUnderJson:
    """Under `--json` a failed validator is an error envelope on stdout."""

    def test_a_raising_validator_publishes_an_envelope(self, tmp_path: Path) -> None:
        """Stdout parses as the failure envelope, and the run exits 1.

        Args:
            tmp_path: A project directory to validate.
        """
        with patch(VALIDATOR) as validator:
            validator.return_value.validate_project.side_effect = RuntimeError("boom")

            result = CliRunner().invoke(miri, ["--json", "validate", str(tmp_path)])

        document = json.loads(result.stdout)
        assert result.exit_code == 1
        assert document["ok"] is False
        assert document["error"]["code"] == ErrorCode.VALIDATION_ERROR.value
