"""Schema validation and the consistency check, which never ran.

Both walked `metadata_info.found_files` and subscripted the value:

    file_path = Path(file_info["path"])

`found_files` holds `FoundFile` models, so that raised `TypeError` on
the first iteration. Both loops sit inside `except Exception`, so the
failure became "Schema validation could not run for X: 'FoundFile'
object is not subscriptable" and a `False` return — every package
carrying MIRI metadata failed both checks, and the reason was buried in
a message nobody read as a defect.

Two more defects were stacked behind the first, unreachable while it
stood: `validate_data` takes a schema *name* and was handed the loaded
schema *document*, and it returns a `ValidationResult` that the caller
tested for truthiness — a pydantic model is always truthy, so the
failure branch could never fire.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from miri_py.core.models import AppConfig
from miri_py.linter.models.layers import MIRIComplianceResult, MIRIMetadataInfo
from miri_py.linter.models.results import FoundFile
from miri_py.linter.validators.miri_compliance import MIRIComplianceValidator


@pytest.fixture
def validator() -> MIRIComplianceValidator:
    """A validator with default configuration.

    Returns:
        The validator under test.
    """
    return MIRIComplianceValidator(AppConfig())


def _metadata_file(directory: Path, name: str, payload: dict[str, str]) -> FoundFile:
    """Write one metadata file and describe it as the walker would.

    Args:
        directory: Where to write it.
        name: The file's name.
        payload: Its JSON content.

    Returns:
        The `FoundFile` record pointing at it.
    """
    path = directory / name
    path.write_text(json.dumps(payload), encoding="utf-8")
    return FoundFile(
        path=str(path), description=name, size=path.stat().st_size, exists=True
    )


class TestSchemaValidationRuns:
    """The loop reaches the file instead of raising on the first line."""

    def test_no_subscript_error_is_reported(
        self, validator: MIRIComplianceValidator, tmp_path: Path
    ) -> None:
        """The TypeError that used to end every run is gone."""
        info = MIRIMetadataInfo(
            found_files={
                "sdk-manifest.json": _metadata_file(
                    tmp_path, "sdk-manifest.json", {"sdk_version": "1.0.0"}
                )
            }
        )
        result = MIRIComplianceResult.model_construct(errors=[], warnings=[])

        validator._validate_schemas(tmp_path, info, result)

        assert not any("not subscriptable" in e for e in result.errors)
        assert not any("could not run" in e for e in result.errors)

    def test_unreadable_file_still_reports(
        self, validator: MIRIComplianceValidator, tmp_path: Path
    ) -> None:
        """A genuine failure is still caught and named.

        The `except` is doing real work; only the defect it was hiding
        has been removed.
        """
        missing = FoundFile(
            path=str(tmp_path / "absent.json"),
            description="absent",
            size=0,
            exists=True,
        )
        info = MIRIMetadataInfo(found_files={"absent.json": missing})
        result = MIRIComplianceResult.model_construct(errors=[], warnings=[])

        assert validator._validate_schemas(tmp_path, info, result) is False
        assert result.errors


class TestConsistencyCheckRuns:
    """The same subscript, in the cross-file check."""

    def test_two_valid_files_are_consistent(
        self, validator: MIRIComplianceValidator, tmp_path: Path
    ) -> None:
        """Two readable files no longer return False via a TypeError."""
        info = MIRIMetadataInfo(
            found_files={
                "a.json": _metadata_file(tmp_path, "a.json", {"k": "v"}),
                "b.json": _metadata_file(tmp_path, "b.json", {"k": "v"}),
            }
        )

        assert validator._check_cross_file_consistency(info) is True

    def test_fewer_than_two_files_short_circuits(
        self, validator: MIRIComplianceValidator, tmp_path: Path
    ) -> None:
        """One file cannot be inconsistent with anything."""
        info = MIRIMetadataInfo(
            found_files={"a.json": _metadata_file(tmp_path, "a.json", {"k": "v"})}
        )

        assert validator._check_cross_file_consistency(info) is True

    def test_malformed_json_is_still_inconsistent(
        self, validator: MIRIComplianceValidator, tmp_path: Path
    ) -> None:
        """The check still fails on what it was meant to catch."""
        good = _metadata_file(tmp_path, "a.json", {"k": "v"})
        bad_path = tmp_path / "b.json"
        bad_path.write_text("{not json", encoding="utf-8")
        bad = FoundFile(path=str(bad_path), description="b", size=9, exists=True)
        info = MIRIMetadataInfo(found_files={"a.json": good, "b.json": bad})

        assert validator._check_cross_file_consistency(info) is False
