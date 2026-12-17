"""A manifest must not claim coverage of a package it could not read.

Reported as miri-py #30. The reporter installed miri on Python 3.11,
their package uses PEP 695 `type` aliases, and four modules failed to
parse. `miri generate` printed four warnings on stderr, wrote the
manifest without those modules, exited 0, and showed nothing in the
results table.

It is worse than the report knew. A manifest with no
`surface_coverage` is read by standard 0.8.0 as describing the WHOLE
importable surface, so the document asserted completeness over a
package the run had demonstrably failed to read. `declared` would not
have been right either: that means the producer chose a narrower
surface, and nobody chose this. The standard has no value meaning
"could not read it all", and inventing one locally is what this project
refuses to do.

So generation refuses. The reporter asked for "fail, or at least list
the skipped files", and this does both: the error names every file that
did not parse, the likely cause, and the two ways out.
"""

from __future__ import annotations

from pathlib import Path
from typing import Final

import pytest

from miri_py.features.generate.engine.generator import MetadataGenerator

PYPROJECT: Final[str] = """[build-system]
requires = ["setuptools>=69"]
build-backend = "setuptools.build_meta"

[project]
name = "sp"
version = "1.0.0"
description = "One module the interpreter cannot parse."
requires-python = ">=3.11"

[tool.setuptools]
package-dir = {"" = "src"}
packages = ["sp"]
"""

GOOD: Final[str] = '''"""Pkg."""

__all__ = ["good"]


def good(x: int) -> int:
    """Good.

    Args:
        x: In.

    Returns:
        Out.
    """
    return x
'''

#: Stands in for source this interpreter is too old to read. The
#: reporter's case was `type QueryParamValue = str | int`, which needs
#: 3.12; the code path is "the file did not parse", and a test that
#: depended on the interpreter's version would pass or fail by
#: accident.
UNPARSEABLE: Final[str] = '"""Future syntax."""\n\ndef broken(:\n    pass\n'


def _project(tmp_path: Path, *, broken: bool) -> Path:
    """A package, optionally carrying a file that will not parse.

    Args:
        tmp_path: The test's directory.
        broken: Whether to include the unparseable module.

    Returns:
        The project root.
    """
    root = tmp_path / ("broken" if broken else "clean")
    (root / "src" / "sp").mkdir(parents=True)
    (root / "pyproject.toml").write_text(PYPROJECT)
    (root / "src" / "sp" / "__init__.py").write_text(GOOD)
    if broken:
        (root / "src" / "sp" / "newsyntax.py").write_text(UNPARSEABLE)
    return root


@pytest.mark.unit
class TestAPartialReadRefuses:
    """#30: no manifest rather than a manifest that overclaims."""

    def test_generation_raises(self, tmp_path: Path) -> None:
        """This wrote the manifest and exited 0."""
        generator = MetadataGenerator(_project(tmp_path, broken=True))

        with pytest.raises(ValueError, match="did not parse"):
            generator.generate_sdk_manifest()

    def test_no_manifest_is_written(self, tmp_path: Path) -> None:
        """The document is the claim, so it must not exist.

        Unlike a wheel after a failed verify, there is nothing useful
        to inspect in a manifest that describes the wrong package.
        """
        project = _project(tmp_path, broken=True)
        generator = MetadataGenerator(project)

        with pytest.raises(ValueError):
            generator.generate_sdk_manifest()

        assert not (generator.output_dir / "sdk-manifest.json").exists()

    def test_the_failing_file_is_named(self, tmp_path: Path) -> None:
        """Four warnings on stderr was all the reporter got."""
        generator = MetadataGenerator(_project(tmp_path, broken=True))

        with pytest.raises(ValueError, match="newsyntax.py"):
            generator.generate_sdk_manifest()

    def test_the_likely_cause_is_named(self, tmp_path: Path) -> None:
        """The reporter fixed it by reinstalling on 3.13.

        Nothing in the output pointed there, so the message says it:
        an interpreter older than the source is the usual cause.
        """
        generator = MetadataGenerator(_project(tmp_path, broken=True))

        with pytest.raises(ValueError, match="3.12"):
            generator.generate_sdk_manifest()


@pytest.mark.unit
class TestACompleteReadStillWorks:
    """The control. Refusing everything would be the easy wrong fix."""

    def test_a_clean_package_generates(self, tmp_path: Path) -> None:
        """Nothing failed to parse, so nothing is withheld."""
        generator = MetadataGenerator(_project(tmp_path, broken=False))

        generator.generate_sdk_manifest()

        assert (generator.output_dir / "sdk-manifest.json").exists()

    def test_a_clean_package_claims_complete_coverage(self, tmp_path: Path) -> None:
        """And it is entitled to, which is the point of refusing above.

        `surface_coverage` absent means complete. That claim is only
        safe because a run that could not read the package no longer
        reaches this line.
        """
        import json

        generator = MetadataGenerator(_project(tmp_path, broken=False))
        generator.generate_sdk_manifest()

        document = json.loads((generator.output_dir / "sdk-manifest.json").read_text())

        assert "surface_coverage" not in document
