#!/usr/bin/env python3
"""Snapshot the corpus, and say what moved between two snapshots.

The dogfood loop has four steps — read the report, change the wheel or
change the linter, rebuild, compare — and the fourth was being done by
eye. Reading two PDFs side by side is how a regression hides: the
number that mattered was on page four of one and page five of the
other, and nobody diffs prose.

This is the fourth step as arithmetic. ``snapshot`` scores every wheel
in the corpus into a numbered generation, JSON beside PDF. ``diff``
reads two generations and prints only what changed: verdicts, substance
row scores, what is newly owed, and what a fix actually bought. A run
that changed nothing prints nothing, which is the point — silence is a
real answer.

Run:
    poetry run python scripts/report_cycle.py snapshot 7
    poetry run python scripts/report_cycle.py diff 6 7
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Final

REPO_ROOT: Final[Path] = Path(__file__).resolve().parents[1]
CORPUS_DIR: Final[Path] = REPO_ROOT / ".generated" / "wheels"
FRAMEWORK_DIST: Final[Path] = REPO_ROOT / ".generated" / "framework-dist" / "dist"
GENERATIONS: Final[Path] = REPO_ROOT / ".generated"
#: Scalars worth reporting when they move, and how to label them.
TRACKED: Final[tuple[tuple[str, str], ...]] = (
    ("symbols_exercised", "symbols exercised by examples"),
    ("symbols_mentioned", "symbols named in docs"),
    ("docs_code_blocks", "fenced python blocks"),
    ("patterns_naming_real", "usage patterns naming real symbols"),
    ("layout_misplaced_files", "teaching files outside the package"),
)


def corpus() -> list[Path]:
    """Every wheel a snapshot scores.

    Returns:
        The vendored corpus plus the freshly built framework wheel,
        in a stable order.
    """
    wheels = sorted(CORPUS_DIR.glob("*.whl"))
    wheels.extend(sorted(FRAMEWORK_DIST.glob("*.whl")))
    return wheels


def _stem(wheel: Path) -> str:
    """The report basename for one wheel.

    Args:
        wheel: The wheel path.

    Returns:
        Its name without the platform tags.
    """
    name = wheel.stem
    for tag in ("-py3-none-any", "-cp313-cp313-macosx_11_0_universal2"):
        name = name.replace(tag, "")
    return name


def rebuild_own_wheels() -> int:
    """Rebuild the wheels this repository produces, before scoring them.

    Our own wheels carry our own source, so every edit makes the
    artifact on disk a ghost of the tree. Scoring a stale wheel is
    worse than not scoring it: the generation looks current, the diff
    reports no movement, and the work that did land is invisible. This
    has happened twice, so the cycle rebuilds rather than trusting
    whatever is lying in the output directory.

    Returns:
        Process exit code: non-zero when a build failed.
    """
    builds = (
        [sys.executable, "scripts/build_framework_wheel.py"],
        [
            sys.executable,
            "-m",
            "miri_py",
            "build",
            "--api-graph",
            "--attest",
            "--output-dir",
            str(CORPUS_DIR),
        ],
    )
    # Our own wheels are named for the current version, so a bump leaves
    # the previous build sitting in the corpus and every later snapshot
    # scores a ghost. Scoring a stale wheel is the failure this function
    # exists to prevent; leaving an old one beside the fresh one is the
    # same failure wearing a different version number.
    for stale in CORPUS_DIR.glob("miri_py-*.whl"):
        stale.unlink()
        print(f"  removed stale {stale.name}")

    for command in builds:
        result = subprocess.run(command, cwd=REPO_ROOT, capture_output=True, text=True)
        if result.returncode == 0:
            continue
        print(f"  BUILD FAILED: {' '.join(command[-3:])}")
        print(f"    {result.stderr.strip()[:300]}")
        return 1
    print("  rebuilt: miri_framework, miri_py")
    return 0


def snapshot(generation: str, pdf: bool, rebuild: bool) -> int:
    """Score the whole corpus into one numbered generation.

    Args:
        generation: The generation number or name.
        pdf: Whether to render PDFs as well as JSON.
        rebuild: Rebuild our own wheels first, so the generation
            describes the current tree rather than an older build.

    Returns:
        Process exit code: non-zero when a wheel could not be scored.
    """
    if rebuild and rebuild_own_wheels():
        return 1
    target = GENERATIONS / f"reports-{generation}"
    target.mkdir(parents=True, exist_ok=True)
    failures = 0
    for wheel in corpus():
        stem = _stem(wheel)
        formats = [("json", target / f"{stem}-report.json")]
        if pdf:
            formats.append(("pdf", target / f"{stem}-report.pdf"))
        for fmt, out in formats:
            result = subprocess.run(
                [
                    sys.executable,
                    "-m",
                    "miri_py",
                    "score",
                    str(wheel),
                    "--format",
                    fmt,
                    "-o",
                    str(out),
                ],
                cwd=REPO_ROOT,
                capture_output=True,
                text=True,
            )
            # A non-conforming wheel exits non-zero by design; only a
            # missing output file means the run actually failed.
            if out.exists():
                continue
            failures += 1
            print(f"  FAILED {stem} ({fmt}): {result.stderr.strip()[:200]}")
        print(f"  {stem}")
    print(f"snapshot written to {target.relative_to(REPO_ROOT)}")
    return 1 if failures else 0


@dataclass(frozen=True)
class WheelSnapshot:
    """One wheel's measurements, as a generation recorded them.

    Attributes:
        conformance: Percentage of assessed weight earned.
        denominator: The weight that was assessed.
        grade: The verdict word.
        health: The severity dashboard.
        shipped: Substance artifacts present.
        artifacts: Substance artifacts inventoried.
        rows: Substance row name to score (None stays None).
        owed: Row names carrying a fix.
        scalars: The tracked substance scalars.
    """

    conformance: int
    denominator: float
    grade: str
    health: float
    shipped: int
    artifacts: int
    rows: dict[str, float | None]
    owed: frozenset[str]
    scalars: dict[str, int]


def _read(path: Path) -> WheelSnapshot | None:
    """One report JSON, reduced to what a diff compares.

    Args:
        path: The report file.

    Returns:
        The snapshot, or None when the file is absent or unreadable.
    """
    if not path.exists():
        return None
    try:
        document: dict[str, Any] = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return None
    scores = document.get("scores", {})
    substance = scores.get("substance") or {}
    documents = substance.get("documents") or []
    return WheelSnapshot(
        conformance=scores.get("conformance", 0),
        denominator=scores.get("effective_denominator", 0),
        grade=scores.get("grade", ""),
        health=scores.get("health", 0.0),
        shipped=sum(1 for row in documents if row.get("present")),
        artifacts=len(documents),
        rows={str(row.get("name")): row.get("score") for row in documents},
        owed=frozenset(str(row.get("name")) for row in documents if row.get("fix")),
        scalars={key: substance.get(key, 0) for key, _ in TRACKED},
    )


def _row_moves(before: WheelSnapshot, after: WheelSnapshot) -> list[str]:
    """Substance rows whose score changed.

    Args:
        before: The earlier snapshot.
        after: The later one.

    Returns:
        One line per moved row, improvements first.
    """
    moves: list[tuple[float, str]] = []
    for name, now in after.rows.items():
        was = before.rows.get(name)
        if was == now:
            continue
        if was is None and now is None:
            continue
        shown_was = "n/a" if was is None else f"{was * 100:.0f}"
        shown_now = "n/a" if now is None else f"{now * 100:.0f}"
        delta = (now or 0.0) - (was or 0.0)
        arrow = "▲" if delta > 0 else "▼"
        moves.append((-delta, f"    {arrow} {name}: {shown_was} → {shown_now}"))
    return [line for _, line in sorted(moves)]


def diff(before_name: str, after_name: str) -> int:
    """Print what moved between two generations.

    Args:
        before_name: The earlier generation.
        after_name: The later generation.

    Returns:
        Process exit code: 1 when any tracked measure regressed.
    """
    before_dir = GENERATIONS / f"reports-{before_name}"
    after_dir = GENERATIONS / f"reports-{after_name}"
    regressed = False
    quiet = True

    for wheel in corpus():
        stem = _stem(wheel)
        before = _read(before_dir / f"{stem}-report.json")
        after = _read(after_dir / f"{stem}-report.json")
        if after is None:
            print(f"{stem}: not in reports-{after_name}")
            continue
        if before is None:
            print(f"{stem}: new in reports-{after_name}")
            quiet = False
            continue

        lines: list[str] = []
        if (before.conformance, before.denominator, before.grade) != (
            after.conformance,
            after.denominator,
            after.grade,
        ):
            lines.append(
                f"    verdict: {before.conformance}% of {before.denominator} "
                f"{before.grade} → {after.conformance}% of "
                f"{after.denominator} {after.grade}"
            )
        if before.shipped != after.shipped:
            lines.append(
                f"    artifacts shipped: {before.shipped}/{before.artifacts} "
                f"→ {after.shipped}/{after.artifacts}"
            )
        lines.extend(_row_moves(before, after))
        for key, label in TRACKED:
            was, now = before.scalars.get(key, 0), after.scalars.get(key, 0)
            if was == now:
                continue
            arrow = "▲" if now > was else "▼"
            lines.append(f"    {arrow} {label}: {was} → {now}")
        cleared = before.owed - after.owed
        if cleared:
            lines.append(f"    no longer owed: {', '.join(sorted(cleared))}")
        newly = after.owed - before.owed
        if newly:
            lines.append(f"    NEWLY OWED: {', '.join(sorted(newly))}")
            regressed = True
        if after.conformance < before.conformance:
            regressed = True

        if not lines:
            continue
        quiet = False
        print(stem)
        print("\n".join(lines))

    if quiet:
        print(f"reports-{before_name} → reports-{after_name}: nothing moved")
    return 1 if regressed else 0


def main() -> int:
    """Run one subcommand.

    Returns:
        Its exit code.
    """
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    take = sub.add_parser("snapshot", help="score the corpus into a generation")
    take.add_argument("generation")
    take.add_argument("--no-pdf", action="store_true", help="JSON only (fast)")
    take.add_argument(
        "--no-rebuild",
        action="store_true",
        help="score the wheels already on disk, ghosts and all",
    )
    compare = sub.add_parser("diff", help="report what moved between two")
    compare.add_argument("before")
    compare.add_argument("after")
    arguments = parser.parse_args()

    if arguments.command == "snapshot":
        return snapshot(
            arguments.generation,
            pdf=not arguments.no_pdf,
            rebuild=not arguments.no_rebuild,
        )
    return diff(arguments.before, arguments.after)


if __name__ == "__main__":
    raise SystemExit(main())
