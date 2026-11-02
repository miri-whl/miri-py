"""A definition dropped from `api_index` must at least be counted.

`api_index` is keyed by bare symbol name, so a name defined in two
modules keeps one entry and the other is lost. One reporter ships 439
endpoint modules each defining `sync`, and measured about 1,760
definitions absent from their manifest. Nothing said so: the manifest
validated and the checks passed.

The key space is the standard's to fix, and 0.8.0 nests module members
rather than flattening them. Until then the count is what a producer
needs, because silence is what makes the loss undiscoverable.

The committee's own reading goes further than ours did. `MIRI-PY-043`
measures its delta between two `api_index` documents, so a symbol that
was never in the index is on neither side: deleting it leaves the delta
empty, which is `condition_not_applicable`, which is an exclusion that
scores full weight. The check built to catch silent removal pays for
one. That is theirs to repair, and it is why the count matters here.
"""

from __future__ import annotations

from pathlib import Path
from typing import Final

import pytest

from miri_py.core.generator import MetadataGenerator

PACKAGE: Final[str] = "cp"

MODULE_SOURCE: Final[str] = (
    '"""A module."""\n\n\ndef sync(x: int) -> int:\n'
    '    """Endpoint.\n\n    Args:\n        x: In.\n\n'
    '    Returns:\n        Out.\n    """\n    return x\n'
)


def _project(root: Path, modules: tuple[str, ...]) -> Path:
    """A package whose modules all define the same name.

    Args:
        root: Where to build it.
        modules: Submodule names, each defining `sync`.

    Returns:
        The project root.
    """
    package = root / PACKAGE
    package.mkdir(parents=True, exist_ok=True)
    (package / "__init__.py").write_text('"""Pkg."""\n')
    for name in modules:
        (package / name).mkdir(parents=True, exist_ok=True)
        (package / name / "__init__.py").write_text(MODULE_SOURCE)
    (root / "pyproject.toml").write_text(
        f'[project]\nname = "{PACKAGE}"\nversion = "1.0.0"\n'
        f'requires-python = ">=3.11"\n'
    )
    return root


@pytest.mark.unit
class TestACollisionIsReported:
    """Silence is the defect; the index shape is the standard's."""

    def test_dropped_definitions_are_counted(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """Three modules define `sync`; two entries are lost."""
        project = _project(tmp_path / "many", ("aaa", "bbb", "ccc"))

        MetadataGenerator(project).generate_sdk_manifest()

        reported = capsys.readouterr().err
        assert (
            "dropped from api_index" in reported
        ), f"a collision was silent: {reported!r}"
        assert (
            "2 definition(s)" in reported
        ), f"the count is wrong; three modules lose two entries: {reported!r}"

    def test_the_colliding_name_is_named(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """A count with no name sends a producer looking blind."""
        project = _project(tmp_path / "named", ("aaa", "bbb"))

        MetadataGenerator(project).generate_sdk_manifest()

        assert "sync" in capsys.readouterr().err


@pytest.mark.unit
class TestNoCollisionIsSilent:
    """The control. A warning on every run would be ignored by week two."""

    def test_a_package_without_collisions_reports_nothing(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """One module, one definition, nothing to say."""
        project = _project(tmp_path / "clean", ("only",))

        MetadataGenerator(project).generate_sdk_manifest()

        assert "dropped from api_index" not in capsys.readouterr().err
