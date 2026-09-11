"""entry_points.txt validation — the three branches, directly.

The golden corpus does not reach this check (it is one of eight the
corpus cannot trigger), so the refactor of this method had no automatic
safety net. These tests are that net, written against the behaviour the
original had rather than the behaviour the new shape suggests.

The trap the flatten had to avoid: the original read the file inside a
`try`, so an undecodable file reported "cannot be read", while an
*empty* file fell through to `content.strip()` being falsy and reported
nothing. Both decode to "" — so the archive keeps "present and decoded"
apart from "present but not decodable", and the empty case stays silent.
"""

from __future__ import annotations

import zipfile
from pathlib import Path

import pytest

from miri_py.linter.rules.validators import WheelStructureValidator
from miri_py.linter.rules.validators.config import ValidatorConfig

CHECK = ValidatorConfig.model_validate({"check_type": "entry_points_validation"})


def _wheel(path: Path, entry_points: bytes | None) -> Path:
    """A wheel with an optional entry_points.txt.

    Args:
        path: Where to write it.
        entry_points: Raw bytes for the file, or None to omit it.

    Returns:
        The wheel path.
    """
    with zipfile.ZipFile(path, "w") as archive:
        archive.writestr("pkg/__init__.py", "")
        archive.writestr("p-1.dist-info/", "")
        archive.writestr("p-1.dist-info/METADATA", "Metadata-Version: 2.1\n")
        if entry_points is not None:
            archive.writestr("p-1.dist-info/entry_points.txt", entry_points)
    return path


@pytest.fixture()
def validator() -> WheelStructureValidator:
    """The validator.

    Returns:
        An instance.
    """
    return WheelStructureValidator()


@pytest.mark.unit
def test_a_wheel_without_entry_points_is_silent(validator, tmp_path: Path) -> None:
    """Most wheels ship none; the check must not invent a finding."""
    wheel = _wheel(tmp_path / "w.whl", None)

    assert validator.validate(wheel, {}, CHECK) == []


@pytest.mark.unit
def test_valid_ini_is_silent(validator, tmp_path: Path) -> None:
    wheel = _wheel(tmp_path / "w.whl", b"[console_scripts]\nfoo = pkg:main\n")

    assert validator.validate(wheel, {}, CHECK) == []


@pytest.mark.unit
def test_an_empty_file_is_silent(validator, tmp_path: Path) -> None:
    """The branch the flatten could most easily have broken.

    Empty and undecodable both decode to the empty string. The original
    reported nothing for empty and a finding for undecodable, and that
    difference had to survive.
    """
    wheel = _wheel(tmp_path / "w.whl", b"")

    assert validator.validate(wheel, {}, CHECK) == []


@pytest.mark.unit
def test_content_without_a_section_header_is_reported(
    validator, tmp_path: Path
) -> None:
    wheel = _wheel(tmp_path / "w.whl", b"foo = pkg:main\n")

    issues = validator.validate(wheel, {}, CHECK)

    assert len(issues) == 1
    assert "INI format" in issues[0].message


@pytest.mark.unit
def test_an_undecodable_file_is_reported_as_unreadable(
    validator, tmp_path: Path
) -> None:
    """Distinct from empty, and distinct from malformed INI."""
    wheel = _wheel(tmp_path / "w.whl", b"\xff\xfe\x00\x80not utf-8")

    issues = validator.validate(wheel, {}, CHECK)

    assert len(issues) == 1
    assert "cannot be read" in issues[0].message


@pytest.mark.unit
def test_the_two_findings_agree_on_everything_but_the_message(
    validator, tmp_path: Path
) -> None:
    """They were built twice, identically but for the message.

    Two constructions is two chances to change one and not the other, so
    the shared fields are asserted equal.
    """
    malformed = validator.validate(_wheel(tmp_path / "a.whl", b"foo = x\n"), {}, CHECK)
    unreadable = validator.validate(
        _wheel(tmp_path / "b.whl", b"\xff\xfe\x00"), {}, CHECK
    )

    for field in ("rule_code", "rule_name", "category", "severity"):
        assert getattr(malformed[0], field) == getattr(unreadable[0], field)
    assert malformed[0].message != unreadable[0].message
