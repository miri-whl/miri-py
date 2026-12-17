"""An example may not import a module from nowhere.

MIRI-PY-015's third clause, reported as miri-py #25: a user's examples
imported `yaml`, their wheel declared `Requires-Dist: PyYAML`, and
nothing in the artifact connected the two. Our first proposal was to
resolve the mapping with `importlib.metadata.packages_distributions()`.
The committee rejected it against a rule our own team contributed at
0.6.0 — "two conformant linters given the same artifact MUST reach the
same verdict on every check, bit for bit" — and they were right: the
answer would have depended on what happened to be installed where the
linter ran.

0.8.0's answer is the `dependencies` field, holding IMPORT names, so
the producer states the mapping once. These tests cover the three
outcomes: a bare import with nothing to account for it, the same import
declared, and an import whose name simply matches a declared
distribution and needs no declaration at all.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Final

import pytest

from miri_py.features.score.engine.context import WheelContext
from miri_py.features.score.engine.implementations._example_deps import (
    undeclared_imports,
)
from tests.unit.linter.checks.test_implementations import build_wheel

EXAMPLE_MEMBER: Final[str] = "example_pkg/examples/uses_yaml.py"
INDEX_MEMBER: Final[str] = "example_pkg-1.2.0.dist-info/AGENT_EXAMPLES.json"
METADATA_MEMBER: Final[str] = "example_pkg-1.2.0.dist-info/METADATA"

EXAMPLE_SOURCE: Final[str] = (
    '"""Reads a config."""\nimport os\n\nimport yaml\n\n'
    "print(yaml.safe_load(os.environ.get('CONFIG', '{}')))\n"
)


def _metadata(*requires: str) -> str:
    """A METADATA document declaring the given requirements.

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


def _index(dependencies: list[str] | None) -> str:
    """An AGENT_EXAMPLES index for the one example.

    Args:
        dependencies: The import names to declare, or None to declare
            the field absent as every pre-0.8.0 index does.

    Returns:
        The serialized document.
    """
    entry: dict = {"file": "uses_yaml.py", "path": EXAMPLE_MEMBER}
    if dependencies is not None:
        entry["dependencies"] = dependencies
    return json.dumps({"version": "1.0", "examples": [entry]})


def _wheel(
    tmp_path: Path, *, requires: tuple[str, ...], dependencies: list[str] | None
) -> Path:
    """A wheel shipping one example that imports `yaml`.

    Args:
        tmp_path: The test's directory.
        requires: What the wheel declares in `Requires-Dist`.
        dependencies: What the example's index entry declares.

    Returns:
        The built wheel.
    """
    return build_wheel(
        tmp_path,
        {
            EXAMPLE_MEMBER: EXAMPLE_SOURCE,
            METADATA_MEMBER: _metadata(*requires),
            INDEX_MEMBER: _index(dependencies),
        },
    )


@pytest.mark.unit
class TestAnUnaccountedImportIsReported:
    """The case #25 was filed about, read the way the standard asks."""

    def test_a_bare_import_is_a_finding(self, tmp_path: Path) -> None:
        """Nothing in the artifact says where `yaml` comes from."""
        context = WheelContext(_wheel(tmp_path, requires=(), dependencies=None))

        problems = undeclared_imports(context)

        assert problems, problems
        assert "yaml" in next(iter(problems.values())), problems

    def test_a_non_matching_distribution_is_not_enough(self, tmp_path: Path) -> None:
        """`Requires-Dist: PyYAML` does not name the module `yaml`.

        This is the mapping the standard refuses to guess at, and the
        reason `dependencies` exists. A linter that resolved it would
        answer differently depending on what was installed.
        """
        context = WheelContext(
            _wheel(tmp_path, requires=("PyYAML>=6",), dependencies=None)
        )

        assert undeclared_imports(context), "the mapping was resolved from somewhere"

    def test_one_example_is_one_finding(self, tmp_path: Path) -> None:
        """MIRI-PY-015 counts examples, not imports.

        Its violation unit is "each example that fails to compile or
        execute", so an example importing three unaccounted modules is
        one defective example. Reporting three would price one file as
        three failures against a population of one.
        """
        wheel = build_wheel(
            tmp_path,
            {
                "example_pkg/examples/greedy.py": (
                    '"""Three."""\nimport yaml\nimport requests\nimport lxml\n\n'
                    "print(yaml, requests, lxml)\n"
                )
            },
        )

        problems = undeclared_imports(WheelContext(wheel))

        assert len(problems) == 1
        assert all(
            name in next(iter(problems.values()))
            for name in ("yaml", "requests", "lxml")
        )


@pytest.mark.unit
class TestADeclaredImportIsAccountedFor:
    """The controls. Both ways an import can be legitimate."""

    def test_the_dependencies_entry_settles_it(self, tmp_path: Path) -> None:
        """The producer states the mapping once, in the artifact."""
        context = WheelContext(
            _wheel(tmp_path, requires=("PyYAML>=6",), dependencies=["yaml"])
        )

        assert undeclared_imports(context) == {}

    def test_a_matching_distribution_needs_no_declaration(self, tmp_path: Path) -> None:
        """`Requires-Dist: yaml` would name the module directly.

        Most dependencies are like this, which is why the field is
        optional: requiring a declaration for every import would put a
        line in every index to restate what METADATA already says.
        """
        context = WheelContext(_wheel(tmp_path, requires=("yaml",), dependencies=None))

        assert undeclared_imports(context) == {}

    def test_the_stdlib_is_never_a_dependency(self, tmp_path: Path) -> None:
        """`os` is imported by the same example and never reported.

        Read from `sys.stdlib_module_names` rather than a list here, so
        it cannot go stale against the Python this runs on.
        """
        context = WheelContext(_wheel(tmp_path, requires=(), dependencies=["yaml"]))

        assert undeclared_imports(context) == {}

    def test_the_package_itself_is_never_a_dependency(self, tmp_path: Path) -> None:
        """An example importing what it demonstrates is the normal case."""
        wheel = build_wheel(
            tmp_path,
            {
                "example_pkg/examples/uses_self.py": (
                    '"""Uses the package."""\nimport example_pkg\n\n'
                    "print(example_pkg)\n"
                )
            },
        )

        assert undeclared_imports(WheelContext(wheel)) == {}
