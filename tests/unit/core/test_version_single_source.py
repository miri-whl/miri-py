"""The version is declared once, and everything that reports it agrees."""

import tomllib
from pathlib import Path

import pytest

import miri_py
from miri_py._version import package_version
from miri_py.core.version_manager import VersionManager

PROJECT_ROOT = Path(__file__).resolve().parents[3]


def pyproject_version() -> str:
    """The version `pyproject.toml` declares, read independently."""
    with (PROJECT_ROOT / "pyproject.toml").open("rb") as handle:
        return tomllib.load(handle)["project"]["version"]


def declared_standard_version() -> str:
    """The MIRI Standard version `[tool.miri]` says this project targets.

    A different number from the one above, despite looking identical
    today: `[project].version` is this package's, `[tool.miri].version`
    is the standard's. They coincide because the tool's version tracks
    the standard it implements, and that is exactly why a guard is
    needed — coincidence is not agreement.
    """
    with (PROJECT_ROOT / "pyproject.toml").open("rb") as handle:
        return tomllib.load(handle)["tool"]["miri"]["version"]


@pytest.mark.unit
class TestOneDeclaration:
    """Every reporter resolves to the same number."""

    def test_the_resolved_version_is_what_pyproject_declares(self):
        """The one lookup traces back to the one declaration."""
        assert package_version() == pyproject_version()

    def test_every_reporter_agrees(self):
        """Three copies of the same `importlib.metadata` lookup stood in
        `__init__`, `VersionManager.get_version` and the lint report's
        `_linter_version`, each with its own fallback — so an
        uninstalled checkout stamped "unknown" into a report while
        `__version__` answered a real number."""
        from miri_framework.reporting.report import _linter_version

        reported = {
            miri_py.__version__,
            package_version(),
            VersionManager.get_version(),
            VersionManager.get_miri_version(),
            _linter_version(),
        }
        assert len(reported) == 1, f"reporters disagree: {sorted(reported)}"


@pytest.mark.unit
class TestOnlyOnePlace:
    """The number is written down exactly once."""

    def test_the_repository_carries_no_second_literal(self):
        """`VERSION` held a second copy that nothing kept in step with
        the declaration, so a half-landed bump reported two different
        versions depending on whether the package was installed."""
        assert not (PROJECT_ROOT / "VERSION").exists(), (
            "VERSION is a second copy of the number; pyproject.toml is "
            "the one the build backend reads"
        )

    def test_no_module_reports_the_current_version_from_a_literal(self):
        """A version literal that means "what we are now" is a copy that
        cannot be bumped.

        Historical records are exempt and deliberately so: a changelog
        entry and a deprecation record state what was true of a past
        release, and bumping to 0.5.0 must not rewrite "deprecated since
        0.2.0". `upgrade_cmd` used to carry a stale `--target-version`
        default naming the standard's version; it now resolves from the
        vendored provenance instead, so it holds no literal and needs no
        exemption.
        """
        historical = {
            "src/miri_py/core/deprecations.py",
            "src/miri_py/features/meta/service/changelog.py",
            # These cite the STANDARD's version, not this package's, in
            # check definitions they build inline. The two numbers are
            # the same from 0.6.0 onward — the tool now tracks the
            # standard it implements — so a literal can no longer be
            # told apart by its value, only by what it names. That
            # ambiguity is the cost of aligning the two version lines
            # and is recorded here rather than discovered later.
            "miri-framework/src/miri_framework/examples/score_conformance.py",
            "miri-framework/src/miri_framework/examples/assert_on_a_document.py",
        }
        # A moved module leaves its exemption naming nothing, and the
        # first release whose number it mentions then fails here.
        missing = sorted(
            name for name in historical if not (PROJECT_ROOT / name).is_file()
        )
        assert missing == [], f"exempt paths that no longer exist: {missing}"
        declared = pyproject_version()
        offenders = [
            name
            for root in (PROJECT_ROOT / "src", PROJECT_ROOT / "miri-framework" / "src")
            for path in root.rglob("*.py")
            if (name := path.relative_to(PROJECT_ROOT).as_posix()) not in historical
            and f'"{declared}"' in path.read_text(encoding="utf-8")
        ]
        assert offenders == [], f"version literal in: {offenders}"

    def test_the_declared_standard_version_matches_the_vendored_checks(self):
        """`[tool.miri].version` names the standard this project targets,
        and the vendored checks are that standard — so a disagreement
        means one of them is lying about which release is being scored.

        It sat at 0.2.0 while the vendored checks were 0.6.0, which no
        test could see because the two numbers live in different files
        and nothing related them.
        """
        from miri_py.features.score.engine import get_registry

        vendored = get_registry().provenance.standard_version
        assert declared_standard_version() == vendored, (
            f"[tool.miri].version says {declared_standard_version()} but the "
            f"vendored checks are {vendored}; re-pin with `make sync-checks` "
            "or correct the declaration"
        )

    def test_only_one_module_looks_the_version_up(self):
        """Three modules each ran their own `importlib.metadata` lookup
        with their own fallback, one answering the literal "unknown"."""
        source = (PROJECT_ROOT / "src").rglob("*.py")
        lookups = [
            path.relative_to(PROJECT_ROOT).as_posix()
            for path in source
            if 'version("miri-py")' in path.read_text(encoding="utf-8")
            or "version(DISTRIBUTION_NAME)" in path.read_text(encoding="utf-8")
        ]
        assert lookups == ["src/miri_py/_version.py"], lookups

    def test_the_consistency_check_passes_on_this_repo(self):
        """`validate_version_consistency` existed with no callers. This
        is the caller: a release that bumps one location and not another
        fails here rather than shipping two versions."""
        report = VersionManager.validate_version_consistency()
        assert report.is_consistent, "\n".join(report.inconsistencies)
        assert report.canonical_version == pyproject_version()
