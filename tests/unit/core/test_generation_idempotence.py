"""Generating twice must produce what generating once did.

`_miri.py` was planned last, after `sdk-manifest.json`. The manifest
therefore described a package that did not yet contain the discovery
module, and `api_index` was missing all seven discovery functions. A
second run, with nothing in the source changed, produced a different
document: the first wrote one entry, the second wrote eight.

It reached the wheel. A single `miri build` on a fresh project shipped a
manifest whose `api_index` named only the package's own function, while
the `__init__.py` in the same wheel re-exported all seven discovery
names.

`MIRI-PY-036` passes either way, because the functions resolve at
runtime and the check is satisfied by behaviour. So nothing failed; the
metadata was just wrong, which is why this went unnoticed.

The fix is ordering alone. `_miri.py` is source the manifest has to
describe, so it is written first.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Final

import pytest

from miri_py.features.generate.engine.generator import MetadataGenerator

PACKAGE: Final[str] = "idem"

#: What `_miri.py` provides and the package re-exports.
DISCOVERY: Final[frozenset[str]] = frozenset(
    {
        "get_agent_metadata",
        "get_docs_dir",
        "get_examples_dir",
        "get_templates_dir",
        "get_usage_guide",
        "list_examples",
        "show_quickstart",
    }
)


def _project(root: Path) -> Path:
    """A minimal package with one public function.

    Args:
        root: Where to build it.

    Returns:
        The project root.
    """
    package = root / PACKAGE
    package.mkdir(parents=True, exist_ok=True)
    (package / "__init__.py").write_text(
        '"""A package."""\n\n\ndef greet(name: str) -> str:\n'
        '    """Greet.\n\n    Args:\n        name: Who.\n\n'
        '    Returns:\n        The greeting.\n    """\n    return name\n'
    )
    (root / "pyproject.toml").write_text(
        f'[project]\nname = "{PACKAGE}"\nversion = "0.1.0"\n'
        f'requires-python = ">=3.11"\n'
    )
    return root


def _api_index(root: Path) -> dict:
    """The generated manifest's api_index.

    Args:
        root: The project root.

    Returns:
        The index.
    """
    written = root / PACKAGE / "agent-metadata" / "sdk-manifest.json"
    return json.loads(written.read_text())["api_index"]


@pytest.mark.unit
class TestGeneratingTwiceChangesNothing:
    """The regression, stated as the property it broke."""

    def test_the_second_run_produces_the_same_index(self, tmp_path: Path) -> None:
        """Same source, two runs, one answer.

        Asserted as equality between runs rather than against a fixed
        list, so this keeps holding when the discovery surface changes.
        """
        project = _project(tmp_path / "twice")

        MetadataGenerator(project).generate_all_metadata()
        first = _api_index(project)
        MetadataGenerator(project).generate_all_metadata()
        second = _api_index(project)

        assert set(first) == set(second), (
            "regenerating changed the declared surface with no source change: "
            f"first {sorted(first)}, second {sorted(second)}"
        )


@pytest.mark.unit
class TestTheFirstRunDescribesWhatItWrote:
    """The index must name the discovery API the same run created."""

    def test_the_discovery_functions_are_indexed_on_the_first_run(
        self, tmp_path: Path
    ) -> None:
        """They were absent until a second run picked `_miri.py` up."""
        project = _project(tmp_path / "once")

        MetadataGenerator(project).generate_all_metadata()

        missing = DISCOVERY - set(_api_index(project))
        assert not missing, f"first run did not index: {sorted(missing)}"

    def test_the_package_surface_is_still_indexed(self, tmp_path: Path) -> None:
        """The control.

        Writing `_miri.py` earlier must not displace what the package
        itself defines, which is the whole point of the index.
        """
        project = _project(tmp_path / "control")

        MetadataGenerator(project).generate_all_metadata()

        assert "greet" in _api_index(project)
