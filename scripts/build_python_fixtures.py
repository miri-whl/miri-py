#!/usr/bin/env python3
"""Build a wheel from each vendored MIRI-PY fixture arm.

`miri score` takes a wheel, not a source tree: the checks read dist-info,
RECORD and the installed layout, none of which exist before a build. So
each arm is materialized from the shared package template, given its own
agent-metadata, and built.

This materializes the arms exactly as the standard's own
``build_python_fixtures.py`` does — same template, same pyproject shape,
same native stub, same SBOM documents, same byte-identity check — but
from the pack vendored at the pinned commit rather than from a checkout.
That is the division ``build_fixture_wheels.py`` already makes for the
consumption pack: vendor the inputs, build here.

The byte-identity check is the load-bearing part. Every arm that is meant
to share the template's source must produce an identical `__init__.py`,
because a finding is only attributable to *metadata* if the code behind
it did not move. Two arms are exempt and say so: the removal arms have to
differ, since a metadata-only removal would be a lie about the code
rather than the removal the check exists to catch.

Usage:
    poetry run python scripts/build_python_fixtures.py
    poetry run python scripts/build_python_fixtures.py --materialize-only
"""

from __future__ import annotations

import argparse
import base64
import datetime
import hashlib
import json
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path
from typing import Final

REPO_ROOT: Final[Path] = Path(__file__).resolve().parent.parent
PACK: Final[Path] = REPO_ROOT / "tests" / "fixtures" / "python"
TEMPLATE: Final[Path] = PACK / "src" / "_template"
DATA: Final[Path] = PACK / "data"
BUILD: Final[Path] = REPO_ROOT / ".generated" / "python-fixtures"

ARM_FILE: Final[str] = "_arm.json"
PACKAGE: Final[str] = "greetlib"

PYPROJECT: Final[str] = """[build-system]
requires = ["setuptools>=69"]
build-backend = "setuptools.build_meta"

[project]
name = "greetlib"
version = "{version}"
description = "Fixture library for the MIRI-PY conformance suite - arm: {arm}"
requires-python = ">=3.9"

[tool.setuptools]
package-dir = {{"" = "src"}}
packages = ["greetlib"]
include-package-data = true

[tool.setuptools.package-data]
greetlib = ["agent-metadata/*.json", "examples/*.py", "docs/*.md"{native_data}]
"""

#: A stub, not a real shared library. MIRI-PY-024 fires on the PRESENCE
#: of a native component in the file inventory and never loads it, so
#: compiling one would add a toolchain dependency and prove nothing this
#: does not. It carries the ELF magic so a scanner sniffing bytes rather
#: than reading extensions classifies it too.
NATIVE_STUB: Final[bytes] = (
    b"\x7fELF" + bytes(12) + b"greetlib fixture stub - not a real shared object\n"
)
NATIVE_DATA_GLOBS: Final[str] = ', "*.so", "libs/*.so"'

#: Each SBOM mode names the component it covers and the purl it uses.
#: `mismatched` covers a library the wheel does not carry; `bad-purl`
#: names the right one with a purl that does not parse.
SBOM_MODES: Final[dict[str, tuple[str, str]]] = {
    "covering": ("libgreet", "pkg:generic/libgreet@2.1.0"),
    "mismatched": ("libssl", "pkg:generic/libssl@3.1.3"),
    "bad-purl": ("libgreet", "pkg:@2.1.0"),
    "unlisted": ("libgreet", "pkg:generic/libgreet@2.1.0"),
}
SBOM_MISSING: Final[str] = "missing"
SBOM_UNLISTED: Final[str] = "unlisted"
SBOM_MEMBER: Final[str] = "sboms/greetlib.cdx.json"

#: Arms whose source must differ from the template, and why it is not a
#: failure of the identity check below.
SOURCE_DIFFERS: Final[tuple[str, ...]] = ("silent-removal", "empty-migration")

#: The 0.8.0 surface arms, which carry a SECOND public module.
#: `surface_coverage`, `surface_scope` and a module entry's `members` all
#: describe a surface spanning more than one file, and a single-module
#: package cannot exercise any of them. The submodule goes on these three
#: rather than into the shared template, because adding it there would
#: leave every other arm's api_index missing a public definition, which
#: is precisely what MIRI-PY-036's reverse-direction clause fires on.
SURFACE_ARMS: Final[tuple[str, ...]] = ("scoped", "surface-gap", "members")

#: greetlib.formatting, verbatim from the upstream builder. The identity
#: check below covers `__init__.py`; this module is byte-compared across
#: the three arms that carry it by `_write_formatting`'s single source.
FORMATTING: Final[str] = '''"""greetlib.formatting — a second public module.

Present only in the 0.8.0 surface arms. `surface_coverage`, `surface_scope` and a module entry's
`members` all describe a surface spanning more than one file, so a single-module package cannot
exercise them.
"""

__all__ = ["render"]


def render(text: str, upper: bool = False) -> str:
    """Return `text`, optionally upper-cased."""
    return text.upper() if upper else text
'''
#: The arm that keeps its committed stamps: being outside the 24-hour
#: build window is the thing it demonstrates.
STAMPS_FROZEN: Final[tuple[str, ...]] = ("stale",)

_ZIP_EPOCH: Final[tuple[int, int, int, int, int, int]] = (1980, 1, 1, 0, 0, 0)
_FILE_MODE: Final[int] = 0o644 << 16
_EXIT_OK: Final[int] = 0
_EXIT_FAILED: Final[int] = 1


def sbom_document(component: str, purl: str) -> dict[str, object]:
    """A CycloneDX document covering one bundled component.

    CycloneDX because MIRI-PY-024's remediation names CycloneDX or SPDX
    and PEP 770 puts either at `.dist-info/sboms/`. The library is
    fictional at a version no registry carries, so no purl here can ever
    join against a real advisory.

    Args:
        component: The component name to declare.
        purl: Its package url, which some arms deliberately malform.

    Returns:
        The document.
    """
    return {
        "bomFormat": "CycloneDX",
        "specVersion": "1.6",
        "version": 1,
        "metadata": {
            "component": {
                "type": "library",
                "name": PACKAGE,
                "purl": f"pkg:pypi/{PACKAGE}@1.1.0",
            }
        },
        "components": [
            {"type": "library", "name": component, "version": "2.1.0", "purl": purl}
        ],
    }


def inject_sbom(wheel: Path, mode: str) -> str:
    """Write `.dist-info/sboms/` into a built wheel, where PEP 770 puts it.

    This happens after the build because `.dist-info/` does not exist
    until the backend writes it, and PEP 770 places SBOM documents inside
    it precisely so scanners find them without a package-specific
    pointer. Putting them in the package instead would produce an arm no
    conforming linter looks at, and a fixture that cannot fail is worse
    than no fixture.

    The `unlisted` mode deliberately omits the RECORD line, which is
    MIRI-PY-024's third clause and also fails MIRI-PY-001. Two checks on
    one arm is normally poor attribution; here it is the point, because
    a file smuggled past RECORD is how a component reaches a wheel the
    manifest does not account for.

    Args:
        wheel: The built wheel, rewritten in place.
        mode: Which document to write, or `missing` to write none.

    Returns:
        A one-line description of what the arm now carries.
    """
    if mode == SBOM_MISSING:
        return "no sboms/ - the defect"

    component, purl = SBOM_MODES[mode]
    payload = (json.dumps(sbom_document(component, purl), indent=2) + "\n").encode()

    with zipfile.ZipFile(wheel) as archive:
        items = {name: archive.read(name) for name in archive.namelist()}
    dist_info = next(
        name.split("/")[0] for name in items if name.endswith(".dist-info/RECORD")
    )
    target = f"{dist_info}/{SBOM_MEMBER}"
    items[target] = payload

    record = f"{dist_info}/RECORD"
    if mode != SBOM_UNLISTED:
        digest = (
            base64.urlsafe_b64encode(hashlib.sha256(payload).digest())
            .rstrip(b"=")
            .decode()
        )
        lines = items[record].decode().splitlines()
        lines.insert(-1, f"{target},sha256={digest},{len(payload)}")
        items[record] = ("\n".join(lines) + "\n").encode()

    with zipfile.ZipFile(wheel, "w", zipfile.ZIP_DEFLATED) as archive:
        for name in sorted(items):
            info = zipfile.ZipInfo(name, date_time=_ZIP_EPOCH)
            info.compress_type = zipfile.ZIP_DEFLATED
            info.external_attr = _FILE_MODE
            archive.writestr(info, items[name])
    suffix = ", unlisted in RECORD" if mode == SBOM_UNLISTED else ""
    return f"sboms/ covers {component}{suffix}"


def _strip_farewell(package: Path) -> None:
    """Remove a public symbol, for the arms whose removal must be real.

    Args:
        package: The materialized package directory.
    """
    init = package / "__init__.py"
    text = init.read_text()
    text = text.replace('__all__ = ["greet", "farewell"]', '__all__ = ["greet"]')
    init.write_text(text[: text.index("def farewell")].rstrip() + "\n")


def _write_lying_example(package: Path) -> None:
    """Write an example naming a symbol the package does not have.

    MIRI-PY-014 is tiered at T1, so a thin example earns less weight and
    still conforms while a lying one fails. The MUST boundary sits at the
    lie, not at thinness, and this is the arm that demonstrates it.

    Args:
        package: The materialized package directory.
    """
    (package / "examples" / "quickstart.py").write_text(
        '"""Install to first result, in four lines."""\n'
        "import greetlib\n\n"
        'print(greetlib.greet("world"))\n'
        "# `shout` appears in no api_index of any release.\n"
        'print(greetlib.shout("world"))\n'
    )


def _write_metadata(arm_dir: Path, package: Path, frozen: bool, now: str) -> int:
    """Copy an arm's agent-metadata, restamping unless it is frozen.

    MIRI-PY-011 requires `generated_at` inside a 24-hour build window, so
    stamps are written here rather than committed: a committed stamp
    ages, and every arm would fail 011 once the pack was a day old.

    Args:
        arm_dir: The vendored arm.
        package: The materialized package directory.
        frozen: Whether this arm keeps its committed stamps.
        now: The build timestamp.

    Returns:
        How many documents were written.
    """
    meta = package / "agent-metadata"
    meta.mkdir()
    for document in sorted(arm_dir.glob("*.json")):
        if document.name == ARM_FILE:
            continue
        loaded = json.loads(document.read_text())
        if not frozen and "generated_at" in loaded:
            loaded["generated_at"] = now
        (meta / document.name).write_text(json.dumps(loaded, indent=2) + "\n")
    return len(list(meta.glob("*.json")))


def materialize() -> tuple[dict[str, str], list[tuple[Path, str]]]:
    """Lay out every arm as a buildable source tree.

    Returns:
        The per-arm source digests (for the identity check) and the
        (root, sbom-mode) pairs to build.
    """
    if BUILD.exists():
        shutil.rmtree(BUILD)
    digests: dict[str, str] = {}
    roots: list[tuple[Path, str]] = []
    now = datetime.datetime.now(datetime.UTC).strftime("%Y-%m-%dT%H:%M:%SZ")

    for arm_dir in sorted(p for p in DATA.iterdir() if p.is_dir()):
        arm = arm_dir.name
        spec = json.loads((arm_dir / ARM_FILE).read_text())
        root = BUILD / arm
        package = root / "src" / PACKAGE
        shutil.copytree(TEMPLATE, package)

        differs = arm.startswith(SOURCE_DIFFERS)
        if differs:
            _strip_farewell(package)
        surface = arm.startswith(SURFACE_ARMS)
        if surface:
            (package / "formatting.py").write_text(FORMATTING)
        if spec.get("example_lies"):
            _write_lying_example(package)

        native = spec.get("native")
        native_data = ""
        if native:
            (package / "_speedups.abi3.so").write_bytes(NATIVE_STUB)
            (package / "libs").mkdir()
            (package / "libs" / "libgreet-2.1.so").write_bytes(NATIVE_STUB)
            native_data = NATIVE_DATA_GLOBS

        documents = 0
        if not spec.get("no_agent_metadata"):
            documents = _write_metadata(
                arm_dir, package, arm.startswith(STAMPS_FROZEN), now
            )

        (root / "pyproject.toml").write_text(
            PYPROJECT.format(version=spec["version"], arm=arm, native_data=native_data)
        )
        # `__init__.py` is what the identity check compares, and the
        # surface arms leave it untouched, so they stay inside it. Only
        # the arms that edit the shared module drop out.
        if not differs:
            digests[arm] = hashlib.sha256(
                (package / "__init__.py").read_bytes()
            ).hexdigest()

        note = ""
        if differs:
            note = "   [source differs by design: the removal is real]"
        elif surface:
            note = "   [carries greetlib/formatting.py: a second public module]"
        elif native:
            note = f"   [bundles a shared library; sboms: {native['sboms']}]"
        print(f"  {arm:24s} v{spec['version']:<7} {documents} document(s){note}")
        roots.append((root, native["sboms"] if native else ""))
    return digests, roots


def build_wheels(roots: list[tuple[Path, str]]) -> int:
    """Build each materialized arm, injecting SBOMs where the arm wants one.

    Args:
        roots: The (source root, sbom mode) pairs from materialization.

    Returns:
        Process exit code.
    """
    try:
        import build  # noqa: F401
    except ImportError:
        print("`build` is not installed: poetry add --group dev build", file=sys.stderr)
        return _EXIT_FAILED

    print("\n  building wheels:")
    for root, sbom_mode in roots:
        completed = subprocess.run(
            [sys.executable, "-m", "build", "--wheel", "--outdir", str(root / "dist")],
            cwd=root,
            capture_output=True,
            text=True,
        )
        if completed.returncode != 0:
            print(
                f"  {root.name}: build failed\n{completed.stderr[-600:]}",
                file=sys.stderr,
            )
            return _EXIT_FAILED
        wheel = next((root / "dist").glob("*.whl"))
        note = inject_sbom(wheel, sbom_mode) if sbom_mode else ""
        print(f"  {root.name:24s} {wheel.name}{'   ' + note if note else ''}")
    return _EXIT_OK


def main() -> int:
    """Materialize every arm, check source identity, and build.

    Returns:
        Process exit code.
    """
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--materialize-only", action="store_true")
    args = parser.parse_args()

    if not TEMPLATE.is_dir():
        print(
            f"template missing: {TEMPLATE} — run scripts/sync_python_fixtures.py",
            file=sys.stderr,
        )
        return _EXIT_FAILED

    digests, roots = materialize()
    unique = set(digests.values())
    if len(unique) != 1:
        print(
            "\nFAIL: the shared source differs across arms that should share it — "
            "a finding would not be metadata-attributable",
            file=sys.stderr,
        )
        for arm, digest in sorted(digests.items()):
            print(f"  {arm:24s} {digest[:16]}", file=sys.stderr)
        return _EXIT_FAILED
    print(
        f"\n  source identical across {len(digests)} arms  sha256:{unique.pop()[:16]}"
    )

    if args.materialize_only:
        return _EXIT_OK
    return build_wheels(roots)


if __name__ == "__main__":
    raise SystemExit(main())
