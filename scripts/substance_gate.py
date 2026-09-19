#!/usr/bin/env python3
"""A fast, deterministic substance gate for wheel documentation.

Not a scorer and not a judge of prose: a FLAG, cheap enough to run on
every build, that tells a human where to look. Three colors per
dimension - RED (nothing there / provably stale), YELLOW (thin - a
human should validate), GREEN (clears the provisional floor). Exit
code is the number of RED flags, so it gates a pipeline the way
kacl-cli does.

Everything is a pure function of the wheel bytes (and, with --against,
a previous wheel): zip + AST + set joins. No execution, no network,
no model. Floors are PROVISIONAL and printed with every run; the
0.5.1 substance proposal (PR miri-standard#15) is where calibrated
floors get decided.

Usage:
    python scripts/substance_gate.py WHEEL [--against PREVIOUS_WHEEL]
"""

from __future__ import annotations

import argparse
import ast
import json
import re
import zipfile
from pathlib import Path
from typing import Final

# Provisional floors - printed on every run, replaced by corpus
# calibration when the standard adopts tiers.
FLOOR_EXAMPLE_COVERAGE: Final[float] = 0.10
FLOOR_DOCS_COVERAGE: Final[float] = 0.10
FLOOR_PATTERNS: Final[int] = 3
FLOOR_DOCS_KB: Final[int] = 2

RED: Final[str] = "RED"
YELLOW: Final[str] = "YELLOW"
GREEN: Final[str] = "GREEN"

_IDENTIFIER: Final[re.Pattern[str]] = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")


class WheelSurface:
    """One wheel's declared surface and shipped documents, from bytes.

    Attributes:
        api: Top-level api_index symbol names.
        example_files: Shipped example module paths.
        doc_files: Shipped markdown paths.
    """

    def __init__(self, wheel_path: Path) -> None:
        """Read the wheel once.

        Args:
            wheel_path: The wheel to inspect.
        """
        self._zip = zipfile.ZipFile(wheel_path)
        names = self._zip.namelist()
        self.api: set[str] = set()
        self.patterns: list[dict] = []
        self.changelog_versions: list[str] = []
        self.migration_text: str = ""
        manifest = self._document(names, "sdk-manifest.json")
        if manifest is not None:
            self.api = {
                key.split(".")[0]
                for key in manifest.get("api_index", {})
                if not key.startswith("_")
            }
        usage = self._document(names, "usage-patterns.json")
        if usage is not None:
            self.patterns = list(usage.get("patterns", []))
        changelog = self._document(names, "changelog.json")
        if changelog is not None:
            self.changelog_versions = [
                str(release.get("version", ""))
                for release in changelog.get("releases", [])
            ]
        migration = self._document(names, "migration-guide.json")
        if migration is not None:
            self.migration_text = json.dumps(migration)
        self.example_files = [
            name
            for name in names
            if "/examples/" in name and name.endswith(".py") and "__init__" not in name
        ]
        self.doc_files = [name for name in names if name.endswith(".md")]

    def _document(self, names: list[str], basename: str) -> dict | None:
        """One agent-metadata document, parsed.

        Args:
            names: The archive's member names.
            basename: The document to find.

        Returns:
            The parsed document, or None when absent or unreadable.
        """
        member = next(
            (n for n in names if n.endswith(f"agent-metadata/{basename}")), None
        )
        if member is None:
            return None
        try:
            loaded = json.loads(self._zip.read(member))
        except ValueError:
            return None
        return loaded if isinstance(loaded, dict) else None

    def example_symbols(self) -> set[str]:
        """Every name an example actually uses.

        Returns:
            Identifiers from names, attributes and imports across all
            shipped examples.
        """
        used: set[str] = set()
        for name in self.example_files:
            try:
                tree = ast.parse(self._zip.read(name).decode())
            except SyntaxError:
                continue
            for node in ast.walk(tree):
                if isinstance(node, ast.Name):
                    used.add(node.id)
                elif isinstance(node, ast.Attribute):
                    used.add(node.attr)
                elif isinstance(node, (ast.Import, ast.ImportFrom)):
                    for alias in node.names:
                        used.add(alias.name.split(".")[-1])
        return used

    def doc_words(self) -> tuple[set[str], int]:
        """Identifier-shaped words across shipped docs, and total bytes.

        Returns:
            The word set and the byte count.
        """
        words: set[str] = set()
        total = 0
        for name in self.doc_files:
            text = self._zip.read(name).decode(errors="replace")
            total += len(text)
            words.update(_IDENTIFIER.findall(text))
        return words, total


def _flag(condition_red: bool, condition_green: bool) -> str:
    """Three-color verdict from two thresholds.

    Args:
        condition_red: True when nothing usable is there.
        condition_green: True when the provisional floor is cleared.

    Returns:
        RED, YELLOW or GREEN.
    """
    if condition_red:
        return RED
    if condition_green:
        return GREEN
    return YELLOW


def gate(wheel_path: Path, against: Path | None) -> int:
    """Run every dimension and print the flag table.

    Args:
        wheel_path: The wheel under inspection.
        against: A previous release to diff for staleness, optional.

    Returns:
        The number of RED flags.
    """
    surface = WheelSurface(wheel_path)
    rows: list[tuple[str, str, str]] = []

    if not surface.api:
        rows.append(("declared surface", RED, "no sdk-manifest api_index"))
        api_total = 0
    else:
        api_total = len(surface.api)
        rows.append(("declared surface", GREEN, f"{api_total} symbols"))

    used = surface.example_symbols()
    exercised = len(surface.api & used)
    coverage = exercised / api_total if api_total else 0.0
    rows.append(
        (
            "examples",
            _flag(
                not surface.example_files,
                coverage >= FLOOR_EXAMPLE_COVERAGE,
            ),
            f"{len(surface.example_files)} file(s), "
            f"{coverage:.0%} of surface exercised",
        )
    )

    words, doc_bytes = surface.doc_words()
    mentioned = len(surface.api & words)
    doc_coverage = mentioned / api_total if api_total else 0.0
    rows.append(
        (
            "docs",
            _flag(
                doc_bytes < FLOOR_DOCS_KB * 1024,
                doc_coverage >= FLOOR_DOCS_COVERAGE,
            ),
            f"{doc_bytes // 1024}KB, {doc_coverage:.0%} of surface mentioned",
        )
    )

    real = sum(
        1
        for pattern in surface.patterns
        if surface.api & set(_IDENTIFIER.findall(json.dumps(pattern)))
    )
    rows.append(
        (
            "usage patterns",
            _flag(not surface.patterns, real >= FLOOR_PATTERNS),
            f"{real} naming real symbols (of {len(surface.patterns)})",
        )
    )

    if against is not None:
        previous = WheelSurface(against)
        removed = previous.api - surface.api
        added = surface.api - previous.api
        recorded_text = surface.migration_text + " ".join(surface.changelog_versions)
        silent = [symbol for symbol in sorted(removed) if symbol not in recorded_text]
        rows.append(
            (
                "delta recorded",
                _flag(bool(silent), not removed and not added or not silent),
                f"+{len(added)}/-{len(removed)} symbols; "
                f"{len(silent)} removal(s) undocumented"
                + (f": {', '.join(silent[:4])}" if silent else ""),
            )
        )
        if surface.changelog_versions:
            rows.append(
                (
                    "changelog current",
                    GREEN if surface.changelog_versions else YELLOW,
                    f"newest entry {surface.changelog_versions[0]}",
                )
            )
        else:
            rows.append(("changelog current", YELLOW, "no changelog.json shipped"))

    print(f"substance gate — {wheel_path.name}")
    print(
        f"  provisional floors: examples {FLOOR_EXAMPLE_COVERAGE:.0%}, "
        f"docs {FLOOR_DOCS_COVERAGE:.0%}/{FLOOR_DOCS_KB}KB, "
        f"patterns {FLOOR_PATTERNS} (calibration: miri-standard PR #15)"
    )
    reds = 0
    for name, color, detail in rows:
        reds += color == RED
        print(f"  [{color:6s}] {name:17s} {detail}")
    print(f"  verdict: {reds} RED flag(s)")
    return reds


def main() -> int:
    """Parse arguments and run the gate.

    Returns:
        The number of RED flags, as the exit code.
    """
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("wheel", type=Path)
    parser.add_argument(
        "--against",
        type=Path,
        default=None,
        help="previous release wheel; enables staleness flags",
    )
    arguments = parser.parse_args()
    return gate(arguments.wheel, arguments.against)


if __name__ == "__main__":
    raise SystemExit(main())
