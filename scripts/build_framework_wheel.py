#!/usr/bin/env python3
"""Build miri-framework as its own wheel, through miri's own pipeline.

The dogfood loop: stage ``miri-framework/src`` into a src-layout
project, run the DOCUMENTED pipeline — ``miri build`` (which generates
agent-metadata into the staged package) and ``miri score`` — and land
wheel plus report in ``.generated/framework-dist/``. The live tree is
never touched; the score is whatever the scorer says.

The dependency list is measured, not guessed: an AST sweep of every
framework module's third-party imports (2026-09-18: click, jinja2,
jsonschema, pydantic, rich, pyyaml).

Usage:
    poetry run python scripts/build_framework_wheel.py [--skip-score]
"""

from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Final

REPO_ROOT: Final[Path] = Path(__file__).resolve().parent.parent
SOURCE: Final[Path] = REPO_ROOT / "miri-framework" / "src" / "miri_framework"
OUT: Final[Path] = REPO_ROOT / ".generated" / "framework-dist"

#: Measured third-party imports of miri_framework (AST sweep).
DEPENDENCIES: Final[tuple[str, ...]] = (
    "click>=8",
    "jinja2>=3",
    "jsonschema>=4",
    "pydantic>=2",
    "rich>=13",
    "PyYAML>=6",
)

PYPROJECT: Final[str] = """\
[build-system]
requires = ["setuptools>=68"]
build-backend = "setuptools.build_meta"

[project]
name = "miri-framework"
version = "{version}"
description = "The shared MIRI kernel: rule engine, operator vocabulary, conformance driver, CLI kit, MCP wire layer, consume and integration engines."
requires-python = ">=3.11"
dependencies = {dependencies}

[tool.setuptools.packages.find]
where = ["src"]

[tool.setuptools.package-data]
miri_framework = ["**/*.json", "**/*.md"]
"""


def _version() -> str:
    """The framework version — miri-py's for now, one repo one cadence.

    Returns:
        The version string.
    """
    sys.path.insert(0, str(REPO_ROOT / "src"))
    from miri_py.core.version_manager import VersionManager

    return VersionManager.get_version()


def main() -> int:
    """Stage, build through miri, score through miri.

    Returns:
        Process exit code.
    """
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--skip-score",
        action="store_true",
        help="stage and build only; skip the scoring pass",
    )
    arguments = parser.parse_args()

    if OUT.exists():
        shutil.rmtree(OUT)
    staged = OUT / "project"
    package_dir = staged / "src" / "miri_framework"
    shutil.copytree(
        SOURCE,
        package_dir,
        ignore=shutil.ignore_patterns("__pycache__"),
    )
    version = _version()
    dependency_list = json.dumps(list(DEPENDENCIES))
    (staged / "pyproject.toml").write_text(
        PYPROJECT.format(version=version, dependencies=dependency_list)
    )

    build = subprocess.run(
        [
            sys.executable,
            "-m",
            "miri_py",
            "build",
            "--api-graph",
            "--attest",
            "--project-path",
            str(staged),
            "--output-dir",
            str(OUT / "dist"),
        ],
        cwd=REPO_ROOT,
    )
    if build.returncode != 0:
        raise SystemExit("miri build failed for the staged framework")
    wheels = sorted((OUT / "dist").glob("*.whl"))
    if not wheels:
        raise SystemExit("miri build produced no wheel")
    print(f"\n  built: {wheels[0].name}")

    if arguments.skip_score:
        return 0
    report_path = OUT / "score.json"
    with report_path.open("w") as sink:
        score = subprocess.run(
            [sys.executable, "-m", "miri_py", "score", str(wheels[0]), "--json"],
            cwd=REPO_ROOT,
            stdout=sink,
        )
    document = json.loads(report_path.read_text())
    scores = document["scores"]
    print(
        f"  score: conformance={scores['conformance']} "
        f"grade={scores['grade']} health={scores['health']} "
        f"(denominator {scores['effective_denominator']}, "
        f"forfeited {scores['forfeited']}, excluded {scores['excluded']})"
    )
    print(f"  report: {report_path}")
    return 0 if score.returncode in (0, 1) else score.returncode


if __name__ == "__main__":
    raise SystemExit(main())
