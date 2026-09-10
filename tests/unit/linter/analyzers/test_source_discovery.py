"""Every analyzer must agree on which directories hold no source.

Four analyzers each had their own `_find_python_files` with a
hand-written exclude set, and the four sets had drifted apart:

    SecurityAnalyzer       7 names
    DocumentationAnalyzer  9 names (added test/tests)
    StyleAnalyzer          8 names (added "*.egg-info")
    TypeAnalyzer           the shared vocabulary

Three of them were missing `.venv` and `.mypy_cache`, so a package with a
virtualenv in it had every installed dependency scanned — bandit ran over
third-party code and reported findings about it. StyleAnalyzer's
`"*.egg-info"` entry never matched anything either: it was listed among
directory *names*, and `demo.egg-info` does not equal the literal
`*.egg-info`.

`ProjectDirectory.names_holding_no_source()` is the vocabulary. These
tests hold every scanner to it.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from miri_py.constants.files import ProjectDirectory
from miri_py.linter.analyzers.security_analyzer import (
    DocumentationAnalyzer,
    SecurityAnalyzer,
)
from miri_py.linter.analyzers.style_analyzer import StyleAnalyzer
from miri_py.linter.analyzers.type_analyzer import TypeAnalyzer

SCANNERS = [SecurityAnalyzer, DocumentationAnalyzer, StyleAnalyzer, TypeAnalyzer]

# Directories that must never be scanned, and why one of them matters
# most: a virtualenv holds every installed dependency.
NEVER_SCANNED = (".venv", ".mypy_cache", "__pycache__", "build", "dist", ".git")


def _tree(root: Path) -> None:
    """Lay out a package with every kind of directory that is not source.

    Args:
        root: An empty directory to populate.
    """
    (root / "pkg").mkdir()
    (root / "pkg" / "real.py").write_text("x = 1\n")
    for name in NEVER_SCANNED:
        (root / name).mkdir(parents=True, exist_ok=True)
        (root / name / "noise.py").write_text("y = 2\n")
    (root / "demo.egg-info").mkdir()
    (root / "demo.egg-info" / "meta.py").write_text("z = 3\n")


@pytest.mark.unit
@pytest.mark.parametrize("scanner", SCANNERS, ids=lambda c: c.__name__)
def test_no_scanner_reaches_into_a_virtualenv(scanner: type, tmp_path: Path) -> None:
    """The defect this test exists for: bandit scanning site-packages."""
    _tree(tmp_path)

    found = {p.name for p in scanner()._find_python_files(tmp_path)}

    assert found == {"real.py"}, (
        f"{scanner.__name__} scanned outside the source tree: "
        f"{sorted(found - {'real.py'})}"
    )


@pytest.mark.unit
@pytest.mark.parametrize("scanner", SCANNERS, ids=lambda c: c.__name__)
def test_every_scanner_honours_the_shared_vocabulary(
    scanner: type, tmp_path: Path
) -> None:
    """A name added to `ProjectDirectory` must reach every scanner."""
    (tmp_path / "pkg").mkdir()
    (tmp_path / "pkg" / "real.py").write_text("x = 1\n")
    for name in ProjectDirectory.names_holding_no_source():
        (tmp_path / name).mkdir(parents=True, exist_ok=True)
        (tmp_path / name / "noise.py").write_text("y = 2\n")

    found = {p.name for p in scanner()._find_python_files(tmp_path)}

    assert "noise.py" not in found, (
        f"{scanner.__name__} does not use "
        f"ProjectDirectory.names_holding_no_source()"
    )


@pytest.mark.unit
def test_the_scanners_agree_with_each_other(tmp_path: Path) -> None:
    """Four implementations, one answer.

    They differed by two names and a glob that never matched, and nothing
    compared them.
    """
    _tree(tmp_path)

    answers = {
        scanner.__name__: sorted(p.name for p in scanner()._find_python_files(tmp_path))
        for scanner in SCANNERS
    }

    assert (
        len(set(map(tuple, answers.values()))) == 1
    ), f"the scanners disagree about what is source: {answers}"
