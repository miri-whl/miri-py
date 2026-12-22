#!/usr/bin/env python3
"""Build two hand-made wheels for a driven tool, to score with `miri score`.

`bare/` holds a tool with a console script and no agent-metadata, which is where
arghos and wayfinder stand today. `lifecycle/` holds the same tool with
`agent-metadata/lifecycle.json` only, the minimum a tool would ship once the
standard accepts the tool kind (miri-standard#31).

Usage:
    poetry run python scripts/build_probe_wheels.py <output folder>
    poetry run miri --json score <output folder>/bare/*.whl
    poetry run miri --json score <output folder>/lifecycle/*.whl

The lifecycle document declares a private distribution, as arghos and wayfinder
are today. Read the score from the JSON report's `scores` and `must_failures`,
not from the exit code.
"""

from __future__ import annotations

import base64
import hashlib
import json
import sys
import zipfile
from pathlib import Path
from typing import Final

NAME: Final[str] = "probetool"
VERSION: Final[str] = "0.1.0"
DIST_INFO: Final[str] = f"{NAME}-{VERSION}.dist-info"
WHEEL_NAME: Final[str] = f"{NAME}-{VERSION}-py3-none-any.whl"

SOURCE: Final[dict[str, str]] = {
    f"{NAME}/__init__.py": f'"""A driven tool."""\n__version__ = "{VERSION}"\n',
    f"{NAME}/cli.py": (
        "def main() -> int:\n"
        '    """Entry point."""\n'
        f'    print("{NAME}")\n'
        "    return 0\n"
    ),
}

LIFECYCLE: Final[dict[str, object]] = {
    "$schema": "https://miri-whl.github.io/schemas/lifecycle-v1.json",
    "miri_lifecycle_version": "0.1",
    "generated_at": "2026-12-20T00:00:00+00:00",
    "identity": {
        "purl": f"pkg:pypi/{NAME}@{VERSION}",
        "distribution": "private",
        "registry": "https://example.invalid/simple/",
        "source_repository": "https://github.com/example/probetool",
    },
    "advisory_sources": [
        {
            "type": "osv",
            "ecosystem": "PyPI",
            "url": "https://api.osv.dev/v1/query",
            "authoritative": True,
        },
        {
            "type": "osv-internal",
            "url": "https://osv.example.invalid/v1/query",
            "authoritative": True,
        },
    ],
    "update_check": {
        "type": "pep700-index",
        "url": f"https://example.invalid/simple/{NAME}/",
    },
    "support": {"status": "active"},
}


def record_line(name: str, content: str) -> str:
    """Return the RECORD line for one file.

    Args:
        name: The file's path inside the wheel.
        content: The file's text.

    Returns:
        The `path,sha256=…,size` line.
    """
    data = content.encode()
    digest = base64.urlsafe_b64encode(hashlib.sha256(data).digest())
    return f"{name},sha256={digest.rstrip(b'=').decode()},{len(data)}"


def build(path: Path, extra: dict[str, str]) -> None:
    """Write one wheel with the probe tool's files plus `extra`.

    Args:
        path: Where to write the wheel.
        extra: More files, by their path inside the wheel.
    """
    files = {**SOURCE, **extra}
    files[f"{DIST_INFO}/METADATA"] = (
        f"Metadata-Version: 2.1\nName: {NAME}\nVersion: {VERSION}\n"
        "Summary: probe\nRequires-Python: >=3.11\n"
    )
    files[f"{DIST_INFO}/WHEEL"] = (
        "Wheel-Version: 1.0\nGenerator: probe\nRoot-Is-Purelib: true\n"
        "Tag: py3-none-any\n"
    )
    files[f"{DIST_INFO}/entry_points.txt"] = (
        f"[console_scripts]\n{NAME} = {NAME}.cli:main\n"
    )
    lines = [record_line(name, content) for name, content in files.items()]
    lines.append(f"{DIST_INFO}/RECORD,,")
    files[f"{DIST_INFO}/RECORD"] = "\n".join(lines) + "\n"
    path.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(path, "w") as wheel:
        for name, content in files.items():
            wheel.writestr(name, content)


def main(argv: list[str]) -> int:
    """Build both wheels under the folder given.

    Args:
        argv: The command-line arguments after the script name.

    Returns:
        0 on success, 2 on a usage error.
    """
    if len(argv) != 1:
        print(__doc__, file=sys.stderr)
        return 2
    out = Path(argv[0])
    build(out / "bare" / WHEEL_NAME, {})
    lifecycle = {
        f"{NAME}/agent-metadata/lifecycle.json": json.dumps(LIFECYCLE, indent=2)
    }
    build(out / "lifecycle" / WHEEL_NAME, lifecycle)
    print(out / "bare" / WHEEL_NAME)
    print(out / "lifecycle" / WHEEL_NAME)
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
