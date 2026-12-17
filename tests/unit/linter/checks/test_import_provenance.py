"""An import has to be explained by the artifact that advertises it.

MIRI-PY-014's T1 clause asks that every documented import resolve
"against the wheel's own package OR its Requires-Dist". Only the first
half was implemented. Anything that was not the wheel's own package was
accepted, under a comment claiming a stdlib and dependency lookup that
did not happen:

    if root != package:
        continue  # stdlib / declared dependency: accepted (lean)

Reported as miri-py #25 with the line `from patitur import
EnhancedClient`, naming a package that exists nowhere and is declared
nowhere. It passed.

This clause can produce false positives in a way the old one could not,
so the controls below carry as much weight as the cases: the standard
library, the wheel's own package, a second package the wheel ships, and
a genuinely declared dependency in both import forms all have to stay
silent. The rule is shared with MIRI-PY-015's third clause, so the two
cannot drift.
"""

from __future__ import annotations

from typing import Final

import pytest

from miri_py.features.score.engine.context import WheelContext
from miri_py.features.score.engine.implementations._imports import _unaccounted_root
from tests.unit.linter.checks.test_implementations import build_wheel

METADATA_MEMBER: Final[str] = "example_pkg-1.2.0.dist-info/METADATA"


def _metadata(*requires: str) -> str:
    """METADATA declaring the given requirements.

    Args:
        *requires: Requirement strings.

    Returns:
        The serialized headers.
    """
    lines = [
        "Metadata-Version: 2.1",
        "Name: example-pkg",
        "Version: 1.2.0",
        "Summary: A fixture.",
    ]
    lines.extend(f"Requires-Dist: {item}" for item in requires)
    return "\n".join(lines) + "\n\n"


@pytest.fixture(name="wheel_with")
def _wheel_with(tmp_path):
    """A builder for a wheel declaring chosen requirements.

    Args:
        tmp_path: The test's directory.

    Returns:
        A callable taking requirement strings and returning a context.
    """

    def build(*requires: str) -> WheelContext:
        directory = tmp_path / ("-".join(requires) or "none")
        directory.mkdir(parents=True, exist_ok=True)
        return WheelContext(
            build_wheel(directory, {METADATA_MEMBER: _metadata(*requires)})
        )

    return build


@pytest.mark.unit
class TestAnUnexplainedImportIsReported:
    """The case #25 was filed about."""

    def test_a_package_that_exists_nowhere_is_unaccounted(self, wheel_with) -> None:
        """`patitur` is neither shipped, declared, nor stdlib."""
        assert _unaccounted_root(wheel_with(), "patitur")

    def test_a_near_miss_on_a_declared_name_is_unaccounted(self, wheel_with) -> None:
        """Declaring `requests` does not explain importing `request`.

        A substring or prefix match here would quietly accept a typo,
        which is the class of defect the clause exists to catch.
        """
        assert _unaccounted_root(wheel_with("requests>=2"), "request")


@pytest.mark.unit
class TestWhatMustStaySilent:
    """The controls. A false positive here blocks a correct release."""

    @pytest.mark.parametrize("module", ["os", "json", "pathlib", "asyncio"])
    def test_the_standard_library_is_accounted_for(
        self, wheel_with, module: str
    ) -> None:
        """Read from `sys.stdlib_module_names`, never a kept list."""
        assert not _unaccounted_root(wheel_with(), module)

    def test_the_wheels_own_package_is_accounted_for(self, wheel_with) -> None:
        """The first half of the clause, which already worked."""
        assert not _unaccounted_root(wheel_with(), "example_pkg")

    def test_a_declared_dependency_is_accounted_for(self, wheel_with) -> None:
        """The half that was missing."""
        assert not _unaccounted_root(wheel_with("packaging>=23"), "packaging")

    def test_a_requirement_with_extras_and_markers_is_read(self, wheel_with) -> None:
        """Real METADATA is not a bare list of names.

        `Requires-Dist: rich[jupyter]>=13; python_version >= "3.11"` has
        to yield `rich`, or every wheel with a conditional dependency
        gets a false positive.
        """
        context = wheel_with('rich[jupyter]>=13; python_version >= "3.11"')

        assert not _unaccounted_root(context, "rich")

    @pytest.mark.parametrize("line", ["from . import thing", "from .. import thing"])
    def test_a_relative_import_is_never_unaccounted(self, tmp_path, line: str) -> None:
        """It names this package, so there is nothing to declare.

        `node.module` is None for a relative import, so the root came
        out as the empty string and the first version of this clause
        reported that the wheel does not declare "". An example inside
        the package importing it relatively is the normal case, and an
        existing substance test caught it on the first run.
        """
        from miri_py.features.score.engine.implementations._imports import (
            _import_problems,
        )

        directory = tmp_path / f"level{line.count('.')}"
        directory.mkdir(parents=True, exist_ok=True)
        context = WheelContext(
            build_wheel(
                directory,
                {"example_pkg/examples/quickstart.py": f"{line}\nprint(thing)\n"},
            )
        )

        problems = _import_problems(context, line, "quickstart.py")

        assert not any("declare" in problem for problem in problems), problems

    def test_normalisation_follows_pep_503(self, wheel_with) -> None:
        """`Requires-Dist: Zope.Interface` explains `zope_interface`.

        Case and separator differences are not typos, and PEP 503 says
        how to compare them.
        """
        assert not _unaccounted_root(wheel_with("Zope.Interface"), "zope_interface")
