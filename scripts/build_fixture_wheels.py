#!/usr/bin/env python3
"""Build installable wheels from the vendored consumption fixture pack.

The consumer family's rules drive ``miri consume`` and ``miri trigger``
as subprocesses, so the fixture variants must be *installed* in the
interpreter that runs them — a recorded surface cannot stand in for an
installed distribution when the invocation is the real CLI.

This script materializes the three source-sharing variants exactly as
the standard's own ``examples/fixtures/build_fixtures.py`` does (same
variant table, same pyproject shape, same byte-identity check), but
from the pack vendored at the pinned SHA under
``tests/fixtures/consumption/`` — CI has no clone of the upstream
repository, and building from the vendored bytes keeps the provenance
chain intact.

Usage:
    poetry run python scripts/build_fixture_wheels.py [--install]
"""

from __future__ import annotations

import argparse
import filecmp
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Final

REPO_ROOT: Final[Path] = Path(__file__).resolve().parent.parent
PACK: Final[Path] = REPO_ROOT / "tests" / "fixtures" / "consumption"
TEMPLATE: Final[Path] = PACK / "src" / "_template"
METADATA: Final[Path] = PACK / "metadata"
OUT: Final[Path] = REPO_ROOT / ".generated" / "fixtures"

#: variant -> (distribution name, import package name, metadata dir or None).
#: Mirrors the standard's build_fixtures.py VARIANTS table verbatim.
VARIANTS: Final[dict[str, tuple[str, str, Path | None]]] = {
    "bare": ("greet-bare", "greet_bare", None),
    "miri": ("greet-miri", "greet_miri", METADATA / "miri"),
    "adversarial": (
        "greet-adversarial",
        "greet_adversarial",
        METADATA / "adversarial",
    ),
}

PYPROJECT: Final[str] = """\
[build-system]
requires = ["setuptools>=68"]
build-backend = "setuptools.build_meta"

[project]
name = "{dist}"
version = "1.0.0"
description = "Consumption fixture ({variant} variant) - identical source, {meta} metadata."
requires-python = ">=3.9"

[tool.setuptools.packages.find]
where = ["src"]

[tool.setuptools.package-data]
"{pkg}" = ["agent-metadata/*.json"]
"""


def build() -> list[Path]:
    """Materialize the variants and build a wheel for each.

    Returns:
        The built wheel paths.

    Raises:
        SystemExit: When the template is missing, byte-identity fails,
            or a wheel build fails.
    """
    if not TEMPLATE.is_dir():
        raise SystemExit(f"vendored template missing: {TEMPLATE}")
    trees = OUT / "trees"
    wheels = OUT / "wheels"
    if OUT.exists():
        shutil.rmtree(OUT)
    wheels.mkdir(parents=True)

    built: dict[str, Path] = {}
    for variant, (dist, pkg, meta_dir) in VARIANTS.items():
        root = trees / variant
        pkg_dir = root / "src" / pkg
        shutil.copytree(TEMPLATE, pkg_dir)
        if meta_dir is not None:
            shutil.copytree(meta_dir, pkg_dir / "agent-metadata")
        (root / "pyproject.toml").write_text(
            PYPROJECT.format(
                dist=dist,
                pkg=pkg,
                variant=variant,
                meta="no" if meta_dir is None else variant,
            )
        )
        built[variant] = pkg_dir

    names = sorted(p.name for p in TEMPLATE.glob("*.py"))
    reference = built["bare"]
    for variant, pkg_dir in built.items():
        diff = [
            n
            for n in names
            if not filecmp.cmp(reference / n, pkg_dir / n, shallow=False)
        ]
        if diff:
            raise SystemExit(f"{variant} source differs from bare in {diff}")

    for variant in VARIANTS:
        completed = subprocess.run(
            [
                sys.executable,
                "-m",
                "pip",
                "wheel",
                "--no-deps",
                "--no-build-isolation",
                "--wheel-dir",
                str(wheels),
                str(trees / variant),
            ],
            capture_output=True,
            text=True,
        )
        if completed.returncode != 0:
            raise SystemExit(f"wheel build failed for {variant}:\n{completed.stderr}")
    return sorted(wheels.glob("*.whl"))


def install(wheel_paths: list[Path]) -> None:
    """Install the built wheels into the current interpreter.

    Args:
        wheel_paths: The wheels ``build`` produced.

    Raises:
        SystemExit: When pip refuses.
    """
    completed = subprocess.run(
        [
            sys.executable,
            "-m",
            "pip",
            "install",
            "--force-reinstall",
            "--no-deps",
            *[str(p) for p in wheel_paths],
        ],
        capture_output=True,
        text=True,
    )
    if completed.returncode != 0:
        raise SystemExit(f"fixture install failed:\n{completed.stderr}")


def main() -> int:
    """Build, and optionally install, the fixture wheels.

    Returns:
        Process exit code.
    """
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--install",
        action="store_true",
        help="pip install the built wheels into this interpreter",
    )
    arguments = parser.parse_args()
    wheel_paths = build()
    for path in wheel_paths:
        print(f"  built {path.name}")
    if arguments.install:
        install(wheel_paths)
        print(f"  installed {len(wheel_paths)} fixture wheel(s)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
