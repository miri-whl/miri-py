"""The .dist-info file-presence family: one body, three policies.

RECORD, INSTALLER and top_level.txt were checked by three ~38-line
methods that differed in the filename and four default strings — one of
which was the severity, defaulting to `error`, `info` and `warning`
respectively. The bodies matched, so a fix to one would not have reached
the others, and only the fallback values told them apart: the playbook's
divergent-default archetype.

The severities differ on purpose (PEP 427 requires RECORD, INSTALLER is
optional, top_level.txt is a recommendation), so they are now keyword
arguments at each call site rather than three buried defaults. These
tests are the guardrail for that: they assert the shared body behaves
identically for all three, and that the deliberate differences survived
the consolidation.
"""

from __future__ import annotations

import zipfile
from pathlib import Path

import pytest

from miri_py.linter.rules.validators import WheelStructureValidator
from miri_py.linter.rules.validators.config import ValidatorConfig

CHECKS: list[tuple[str, str, str]] = [
    ("record_file_validation", "RECORD", "error"),
    ("installer_file_validation", "INSTALLER", "info"),
    ("top_level_validation", "top_level.txt", "warning"),
]


def _wheel(path: Path, *, present: set[str]) -> Path:
    """A wheel carrying an explicit .dist-info directory entry.

    The entry matters: the check locates `.dist-info/` by scanning the
    namelist for an entry ending in that separator, and `zipfile` lists
    directories only when they were written explicitly. A wheel built
    without one is silently exempt from all three checks — pre-existing
    behaviour, pinned separately below.

    Args:
        path: Where to write the wheel.
        present: Which .dist-info files to include.

    Returns:
        The wheel path.
    """
    with zipfile.ZipFile(path, "w") as archive:
        archive.writestr("pkg/__init__.py", "")
        archive.writestr("pkg-1.0.dist-info/", "")
        archive.writestr("pkg-1.0.dist-info/METADATA", "Metadata-Version: 2.1\n")
        for name in sorted(present):
            archive.writestr(f"pkg-1.0.dist-info/{name}", "")
    return path


@pytest.mark.unit
@pytest.mark.parametrize(("check", "filename", "severity"), CHECKS)
def test_a_present_file_raises_nothing(
    tmp_path: Path, check: str, filename: str, severity: str
) -> None:
    """Identical behaviour across all three, from one body."""
    wheel = _wheel(tmp_path / "w.whl", present={filename})

    assert WheelStructureValidator().validate(wheel, {}, ValidatorConfig.model_validate({"check_type": check})) == []


@pytest.mark.unit
@pytest.mark.parametrize(("check", "filename", "severity"), CHECKS)
def test_a_missing_file_is_reported_at_its_own_severity(
    tmp_path: Path, check: str, filename: str, severity: str
) -> None:
    """The deliberate difference the consolidation had to preserve.

    Folding these into one body without keeping the severity per call
    site would have flattened three policies into whichever default the
    author happened to keep.
    """
    wheel = _wheel(tmp_path / "w.whl", present=set())

    issues = WheelStructureValidator().validate(wheel, {}, ValidatorConfig.model_validate({"check_type": check}))

    assert len(issues) == 1
    assert issues[0].severity == severity
    assert filename in issues[0].message


@pytest.mark.unit
@pytest.mark.parametrize(("check", "filename", "severity"), CHECKS)
def test_the_rule_config_overrides_every_default(
    tmp_path: Path, check: str, filename: str, severity: str
) -> None:
    """A rule may set the severity; the default is only a fallback."""
    wheel = _wheel(tmp_path / "w.whl", present=set())

    issues = WheelStructureValidator().validate(
        wheel, {}, ValidatorConfig.model_validate({"check_type": check, "severity": "critical"})
    )

    assert issues[0].severity == "critical"


@pytest.mark.unit
@pytest.mark.parametrize(("check", "filename", "severity"), CHECKS)
def test_a_wheel_with_no_dist_info_entry_is_exempt(
    tmp_path: Path, check: str, filename: str, severity: str
) -> None:
    """Pinned as it behaves, not as it ought to.

    Locating `.dist-info/` by namelist suffix means a wheel written
    without an explicit directory entry — which many build backends omit
    — passes all three checks regardless of what it contains. That is
    pre-existing and unchanged by the consolidation; recording it here so
    the next reader meets it as a known limitation rather than a
    surprise.
    """
    wheel = tmp_path / "nodir.whl"
    with zipfile.ZipFile(wheel, "w") as archive:
        archive.writestr("pkg/__init__.py", "")
        archive.writestr("pkg-1.0.dist-info/METADATA", "Metadata-Version: 2.1\n")

    assert WheelStructureValidator().validate(wheel, {}, ValidatorConfig.model_validate({"check_type": check})) == []
