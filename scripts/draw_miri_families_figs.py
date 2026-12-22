"""Hand-built SVG figures for docs/project/miri-families.md: figures 1 to 4.

Run:  poetry run python scripts/draw_miri_families_figs.py
Then: poetry run python scripts/render_doc_pdf.py docs/project/miri-families.md

The figures use the primitives in `_svg_figures.py`, so every label is 12.5 px
or more in a 700 px drawing and prints at 9 pt or more in the A4 PDF. Every
label goes through `_fit`, which refuses one wider than its box.
"""

from __future__ import annotations

import sys
from collections.abc import Callable
from pathlib import Path
from typing import Final

sys.path.insert(0, str(Path(__file__).resolve().parent))

from _svg_figures import (  # noqa: E402
    ACCENT,
    BOLD_CHAR,
    GOOD,
    INK,
    MONO,
    TINT,
    TITLE,
    W,
    arrow,
    band,
    box,
    head,
    label,
    pill,
    text,
)

OUT: Final[Path] = (
    Path(__file__).resolve().parents[1] / "docs" / "project" / "miri-families"
)
PLAIN_CHAR: Final[float] = 6.6  # one regular 12.5 px character, generously
MONO_CHAR: Final[float] = 7.6  # one 12.5 px Menlo character
TITLE_CHAR: Final[float] = 8.6  # one bold 14.5 px character
PAD: Final[int] = 12


def _fit(words: str, room: float, kind: str = "plain") -> str:
    """Refuse a label wider than the room it is drawn in.

    Args:
        words: The label.
        room: The width available, in pixels.
        kind: plain, bold, mono or title.

    Returns:
        The label, unchanged.

    Raises:
        ValueError: The label would overflow its box.
    """
    per_char = {
        "plain": PLAIN_CHAR,
        "bold": BOLD_CHAR,
        "mono": MONO_CHAR,
        "title": TITLE_CHAR,
    }[kind]
    if len(words) * per_char > room:
        raise ValueError(f"{words!r} needs {len(words) * per_char:.0f} px of {room}")
    return words


def _rows(x: float, y: float, rows: list[str], room: float) -> list[str]:
    """Body lines one row apart, each checked against its box.

    Args:
        x: Left edge.
        y: Baseline of the first line.
        rows: The lines.
        room: The width available.

    Returns:
        The SVG elements.
    """
    return [text(x, y + index * 19, _fit(row, room)) for index, row in enumerate(rows)]


def _pill(x: float, y: float, words: str, kind: str, room: float) -> list[str]:
    """A status pill, checked against its box.

    Args:
        x: Left.
        y: Top.
        words: The pill's text.
        kind: A key of PILLS.
        room: The width available.

    Returns:
        The SVG elements.
    """
    elements, width = pill(x, y, words, kind)
    if width > room:
        raise ValueError(f"pill {words!r} is {width} px wide in {room}")
    return elements


def families() -> str:
    """Figure 1: what each family judges, and the subject miri takes.

    Returns:
        The SVG document.
    """
    left, left_w = 12, 232
    mid, mid_w = 268, 176
    right, right_w = 468, 220
    rows = [
        (
            "A Python wheel",
            ["a library, or a tool", "people and agents drive"],
            "MIRI-PY",
            ["43: 31 MUST, 12 SHOULD", "Python only"],
            False,
            "a .whl file",
            ["miri score <wheel>"],
        ),
        (
            "A command-line program",
            ["any language, public", "or private"],
            "MIRI-CLI",
            ["43: 36 MUST, 7 SHOULD", "any language"],
            False,
            "the program's argv",
            ["run with --describe,", "--json, --help, ..."],
        ),
        (
            "An MCP server",
            ["any language, with or", "without a CLI"],
            "MIRI-MCP",
            ["11 proposed checks", "any language"],
            True,
            "a launch command or URL",
            ["stdio or HTTP"],
        ),
        (
            "A discovery server",
            ["serves installed", "packages' MIRI metadata"],
            "MIRI-SURFACE",
            ["18 checks, all MUST", "content over MCP"],
            False,
            "the launch command",
            ["today: miri mcp"],
        ),
    ]
    height = 40 + len(rows) * 96
    out = head(height, "f")
    out.append(label(left + 2, 20, "WHAT THE PROJECT SHIPS"))
    out.append(label(mid + 2, 20, "FAMILY"))
    out.append(label(right + 2, 20, "THE SUBJECT MIRI TAKES"))
    for index, (thing, notes, name, facts, dashed, subject, how) in enumerate(rows):
        y = 34 + index * 96
        out.append(box(left, y, left_w, 82))
        out.append(
            text(
                left + PAD,
                y + 24,
                _fit(thing, left_w - 2 * PAD, "bold"),
                weight=700,
                fill=INK,
            )
        )
        out += _rows(left + PAD, y + 47, notes, left_w - 2 * PAD)
        out.append(arrow(f"M{left + left_w},{y + 41} L{mid - 4},{y + 41}", "f"))
        out.append(
            box(
                mid, y, mid_w, 82, dashed=dashed, fill=TINT, edge=ACCENT, edge_width=1.4
            )
        )
        out.append(
            text(
                mid + PAD,
                y + 25,
                _fit(name, mid_w - 2 * PAD, "title"),
                size=TITLE,
                weight=700,
                fill=INK,
            )
        )
        out += _rows(mid + PAD, y + 48, facts, mid_w - 2 * PAD)
        out.append(arrow(f"M{mid + mid_w},{y + 41} L{right - 4},{y + 41}", "f"))
        out.append(box(right, y, right_w, 82))
        out.append(
            text(
                right + PAD,
                y + 24,
                _fit(subject, right_w - 2 * PAD, "bold"),
                weight=700,
                fill=INK,
            )
        )
        for line, words in enumerate(how):
            out.append(
                text(
                    right + PAD,
                    y + 48 + line * 19,
                    _fit(words, right_w - 2 * PAD, "mono"),
                    family=MONO,
                )
            )
    out.append("</svg>")
    return "\n".join(out)


SCENARIO_W: Final[int] = 204
CELL_W: Final[int] = 117


def matrix() -> str:
    """Figure 2: the four scenarios, and which families run on each.

    Returns:
        The SVG document.
    """
    columns = ["MIRI-PY", "MIRI-CLI", "MIRI-MCP", "MIRI-SURFACE"]
    scenarios = [
        (
            "1. A wheel only",
            "Patitur's libraries",
            [("runs", "green", ["as a library"]), None, None, None],
        ),
        (
            "2. A CLI only",
            "a Go or Rust binary",
            [None, ("runs", "green", ["any language"]), None, None],
        ),
        (
            "3. An MCP server only",
            "a server, any language",
            [None, None, ("runs", "green", ["on its own"]), None],
        ),
        (
            "4. A CLI and a server",
            "miri, arghos, wayfinder",
            [
                ("tool kind", "plan", ["five MUSTs", "conditional"]),
                ("runs", "green", ["their CLIs"]),
                ("runs", "green", ["plus the", "cross-check"]),
                ("miri only", "amber", ["its discovery", "server"]),
            ],
        ),
    ]
    heights = [
        52 + 19 * max(len(cell[2]) for cell in cells if cell)
        for _name, _example, cells in scenarios
    ]
    top = 40
    height = top + sum(heights)
    out = head(height, "m")
    out.append(label(14, 24, "WHAT SHIPS"))
    for index, name in enumerate(columns):
        x = 12 + SCENARIO_W + 8 + index * CELL_W
        out.append(
            text(
                x + 10,
                24,
                _fit(name, CELL_W - 12, "bold"),
                weight=700,
                fill=ACCENT,
            )
        )
    for row, (name, example, cells) in enumerate(scenarios):
        y = top + sum(heights[:row])
        row_h = heights[row]
        tint = GOOD[0] if row == len(scenarios) - 1 else "#ffffff"
        out.append(box(12, y, W - 24, row_h - 8, fill=tint))
        out.append(
            text(
                24,
                y + 30,
                _fit(name, SCENARIO_W - 16, "bold"),
                weight=700,
                fill=INK,
            )
        )
        out += _rows(24, y + 54, [example], SCENARIO_W - 16)
        for index, cell in enumerate(cells):
            x = 12 + SCENARIO_W + 8 + index * CELL_W
            if cell is None:
                out += _pill(x + 10, y + 14, "no", "grey", CELL_W - 20)
                continue
            words, kind, notes = cell
            out += _pill(x + 10, y + 14, words, kind, CELL_W - 20)
            out += _rows(x + 10, y + 52, notes, CELL_W - 14)
    out.append("</svg>")
    return "\n".join(out)


STAGE_W: Final[int] = 216


def _items(x: float, y: float, items: list[list[str]], room: float) -> list[str]:
    """Separate items, each one or more lines, with a gap between items.

    Args:
        x: Left edge.
        y: Baseline of the first line.
        items: The items, each a list of lines.
        room: The width available.

    Returns:
        The SVG elements.
    """
    out: list[str] = []
    for item in items:
        out += _rows(x, y, item, room)
        y += len(item) * 19 + 9
    return out


def lifecycle() -> str:
    """Figure 3: what miri writes, and what it judges at each stage.

    Returns:
        The SVG document.
    """
    out = head(394, "l")
    out += band(0, 132, "MIRI WRITES: MIRI-PY ONLY")
    makers = [
        ("miri init", ["sets up config and", "metadata templates"]),
        ("miri generate", ["writes agent-", "metadata/*.json"]),
        ("miri build", ["builds the wheel", "with it inside"]),
    ]
    for index, (name, notes) in enumerate(makers):
        x = 12 + index * 176
        out.append(box(x, 34, 150, 84))
        out.append(
            text(
                x + PAD,
                58,
                _fit(name, 150 - 2 * PAD, "mono"),
                weight=700,
                fill=INK,
                family=MONO,
            )
        )
        out += _rows(x + PAD, 82, notes, 150 - 2 * PAD)
        if index < len(makers) - 1:
            out.append(arrow(f"M{x + 150},76 L{x + 172},76", "l"))
    out += _rows(540, 66, ["MIRI-CLI, MCP and", "SURFACE write", "nothing"], 148)
    out += band(144, 216, "MIRI JUDGES: EVERY FAMILY")
    stages = [
        (
            "Dev loop",
            [
                ["miri check and validate", "read the source"],
                ["miri score a local wheel"],
                ["conformance on the", "program you just built"],
            ],
        ),
        (
            "CI gate",
            [
                ["judge what the build", "made, in every family", "that applies"],
                ["fail on a MUST failure", "in any of them"],
            ],
        ),
        (
            "Release",
            [
                ["--previous-release", "catches silent removals"],
                ["--network checks URLs", "and attestations"],
                ["--execute runs examples", "in a throwaway container"],
            ],
        ),
    ]
    for index, (name, items) in enumerate(stages):
        x = 12 + index * (STAGE_W + 13)
        out.append(box(x, 172, STAGE_W, 176))
        out.append(
            text(
                x + PAD,
                196,
                _fit(name, STAGE_W - 2 * PAD, "title"),
                size=TITLE,
                weight=700,
                fill=INK,
            )
        )
        out += _items(x + PAD, 222, items, STAGE_W - 2 * PAD)
        if index < len(stages) - 1:
            out.append(arrow(f"M{x + STAGE_W},260 L{x + STAGE_W + 11},260", "l"))
    out.append(arrow("M439,118 L439,170", "l", accent=True))
    out.append(text(430, 162, _fit("the wheel", 80), fill=ACCENT, anchor="end"))
    out += _rows(
        12,
        382,
        ["No family calls a language model: the same input gives the same report."],
        W - 24,
    )
    out.append("</svg>")
    return "\n".join(out)


FAMILY_W: Final[int] = 163


def status() -> str:
    """Figure 4: what each family can judge today, and what is planned.

    Returns:
        The SVG document.
    """
    families_ = [
        (
            "MIRI-PY",
            ["any wheel, by", "miri score; it", "assumes a library"],
            ("any wheel", "green"),
            ("tool kind", "plan"),
            "std #31",
        ),
        (
            "MIRI-CLI",
            ["subject fixed to", "miri; 24 rules for", "43 checks"],
            ("miri only", "red"),
            ("any argv", "plan"),
            "#82, #83",
        ),
        (
            "MIRI-MCP",
            ["no family yet;", "nothing checks a", "server's behaviour"],
            ("nothing", "grey"),
            ("any server", "plan"),
            "#84, std #33",
        ),
        (
            "MIRI-SURFACE",
            ["subject fixed to", "miri mcp; 12 rules", "for 18 checks"],
            ("miri only", "red"),
            ("no issue yet", "grey"),
            "",
        ),
    ]
    out = head(262, "s")
    for index, (name, rows, today, planned, issues) in enumerate(families_):
        x = 12 + index * (FAMILY_W + 8)
        room = FAMILY_W - 2 * 10
        out.append(box(x, 8, FAMILY_W, 246))
        out.append(
            text(
                x + 10,
                32,
                _fit(name, room, "title"),
                size=TITLE,
                weight=700,
                fill=INK,
            )
        )
        out += _rows(x + 10, 56, rows, room)
        out.append(text(x + 10, 132, "Today", weight=700, fill=INK))
        out += _pill(x + 10, 138, today[0], today[1], room)
        out.append(text(x + 10, 180, "Planned", weight=700, fill=INK))
        out += _pill(x + 10, 186, planned[0], planned[1], room)
        if issues:
            out.append(text(x + 10, 238, _fit(issues, room)))
    out.append("</svg>")
    return "\n".join(out)


FIGURES: Final[dict[str, Callable[[], str]]] = {
    "1-families.svg": families,
    "2-scenarios.svg": matrix,
    "3-lifecycle.svg": lifecycle,
    "4-status.svg": status,
}


def main() -> int:
    """Write every figure.

    Returns:
        The process exit code.
    """
    OUT.mkdir(parents=True, exist_ok=True)
    for name, draw in FIGURES.items():
        (OUT / name).write_text(draw() + "\n", encoding="utf-8")
        print(f"wrote {OUT / name}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
