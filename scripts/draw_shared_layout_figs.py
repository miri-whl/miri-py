"""Hand-built SVG figures for docs/project/shared-layout.md: figures 1 to 4.

Run:  poetry run python scripts/draw_shared_layout_figs.py
Then: poetry run python scripts/render_doc_pdf.py docs/project/shared-layout.md

The figures use the primitives in `_svg_figures.py`, so every label is 12.5 px
or more in a 700 px drawing and prints at 9 pt or more in the A4 PDF.
"""

from __future__ import annotations

import sys
from collections.abc import Callable
from pathlib import Path
from typing import Final

sys.path.insert(0, str(Path(__file__).resolve().parent))

from _svg_figures import (  # noqa: E402
    ACCENT,
    BAD,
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
    lines,
    pill,
    text,
    tree,
)

OUT: Final[Path] = (
    Path(__file__).resolve().parents[1] / "docs" / "project" / "shared-layout"
)
FAMILY_W: Final[int] = 163


def _family(
    x: float,
    y: float,
    name: str,
    rows: list[str],
    today: tuple[str, str],
    after: tuple[str, str],
) -> list[str]:
    """One check family: its name, what it covers, and two pills.

    Args:
        x: Left.
        y: Top.
        name: The family's name.
        rows: What it covers, one short line each.
        today: The pill for today, as (words, kind).
        after: The pill after the judge steps, as (words, kind).

    Returns:
        The SVG elements.
    """
    out = [box(x, y, FAMILY_W, 212)]
    out.append(text(x + 10, y + 24, name, size=TITLE, weight=700, fill=INK))
    out += lines(x + 10, y + 48, rows)
    out.append(text(x + 10, y + 128, "Today", weight=700, fill=INK))
    out += pill(x + 10, y + 134, today[0], today[1])[0]
    out.append(text(x + 10, y + 172, "After the plan", weight=700, fill=INK))
    out += pill(x + 10, y + 176, after[0], after[1])[0]
    return out


def judge() -> str:
    """Figure 1: what each family judges today, and after the judge steps.

    Returns:
        The SVG document.
    """
    out = head(390, "j")
    out += band(0, 118, "WHAT THE THREE TOOLS SHIP")
    for index, (name, parts) in enumerate(
        [
            ("arghos", "wheel · CLI · MCP server"),
            ("wayfinder", "wheel · CLI · MCP server"),
            ("miri", "wheel · CLI · two MCP servers"),
        ]
    ):
        x = 12 + index * 226
        out.append(box(x, 34, 214, 70))
        out.append(text(x + 12, 60, name, size=TITLE, weight=700, fill=INK))
        out.append(text(x + 12, 84, parts))
    out += band(130, 260, "MIRI'S CHECK FAMILIES")
    families = [
        (
            "MIRI-PY · 43",
            ["any wheel, by", "miri score; written", "for importable", "libraries"],
            ("runs on all three", "green"),
            ("tools exempt (D5)", "plan"),
        ),
        (
            "MIRI-CLI · 43",
            [
                "24 rules, subject",
                "fixed to miri's",
                "own CLI; 15 MUSTs",
                "have no rule",
            ],
            ("miri only", "red"),
            ("any named CLI", "plan"),
        ),
        (
            "MIRI-SURFACE · 18",
            ["miri's discovery", "server, by name", "", ""],
            ("miri only", "red"),
            ("unchanged", "grey"),
        ),
        (
            "MCP producer",
            ["confirm tokens,", "background runs,", "annotations", ""],
            ("no family", "grey"),
            ("new family (D4)", "plan"),
        ),
    ]
    for index, (name, rows, today, after) in enumerate(families):
        x = 12 + index * (FAMILY_W + 8)
        out += _family(x, 164, name, [row for row in rows if row], today, after)
    out.append("</svg>")
    return "\n".join(out)


def trust() -> str:
    """Figure 2: what can write into the judge, and what would stop it.

    Returns:
        The SVG document.
    """
    out = head(404, "t")
    out.append(label(14, 20, "WHAT CAN WRITE"))
    out.append(label(W - 14, 20, "WHAT WOULD STOP IT", "end"))
    writers = [
        (
            "An agent over MCP",
            ["generate or init with an", "output folder in the judge"],
        ),
        ("An agent's own file tools", ["Edit and Write on any", "file in the project"]),
        ("Code miri runs", ["the build backend; the", "examples --execute runs"]),
    ]
    for index, (name, rows) in enumerate(writers):
        y = 34 + index * 122
        out.append(box(12, y, 196, 96, fill=BAD[0], edge=BAD[1]))
        out.append(text(24, y + 26, name, weight=700, fill=INK))
        out += lines(24, y + 50, rows)
        out.append(arrow(f"M208,{y + 48} L252,{y + 48}", "t", accent=True))
    out.append(box(256, 34, 188, 340, fill=TINT, edge=ACCENT, edge_width=1.6))
    out.append(
        text(350, 62, "The judge", size=TITLE, weight=700, fill=INK, anchor="middle")
    )
    out += tree(
        270,
        96,
        [("rules/", ""), ("score/engine/", ""), ("miri.yaml", ""), (".venv/…/", "")],
        0,
    )
    out += lines(
        270,
        196,
        [
            "the rule YAML, the",
            "scoring code, the",
            "wiring, and the",
            "vendored checks",
            "package with its",
            "manifest",
        ],
    )
    guards = [
        (
            "J1: refuse writes",
            ["into installed packages,", "the judge's folders"],
            "plan",
        ),
        (
            "J1: pin the checks",
            ["compare commit and digest", "with what miri ships"],
            "plan",
        ),
        ("X1: sandbox profile", ["mounts the judge", "read-only"], "plan"),
    ]
    for index, (name, rows, _kind) in enumerate(guards):
        y = 34 + index * 122
        out.append(box(492, y, 196, 96, dashed=True, fill=GOOD[0], edge=GOOD[1]))
        out.append(text(504, y + 26, name, weight=700, fill=INK))
        out += lines(504, y + 50, rows)
        out.append(arrow(f"M488,{y + 48} L448,{y + 48}", "t", dashed=True))
    out.append("</svg>")
    return "\n".join(out)


def layout() -> str:
    """Figure 3: the package today, and after step L1.

    Returns:
        The SVG document.
    """
    today = [
        ("app/", "cli.py, mcp/"),
        ("core/", "25 modules, mcp/"),
        ("features/", "9, none with models.py"),
        ("linter/", "10,869 lines, to go"),
        ("constants/", "used by up to 8"),
        ("schemas/", "read from 7 places"),
        ("templates/", "generation"),
        ("docs/ examples/", "MIRI data"),
        ("_miri.py", "written by generate"),
        ("agent-metadata/", "MUST be here"),
        ("_aliases.py", "to go in 0.14.0"),
    ]
    target = [
        ("app/", "cli.py, mcp/"),
        ("core/", "cli/, mcp/, shared"),
        ("data/", "schemas, templates,"),
        ("", "rules, the PDF template"),
        ("features/<f>/", "models.py, engine/,"),
        ("", "service, cli, mcp.py,"),
        ("", "report/"),
        ("_miri.py", "allowed (D13)"),
        ("agent-metadata/", "allowed (D13)"),
    ]
    height = 64 + len(today) * 21 + 70
    out = head(height, "l")
    out += band(0, height, "MIRI_PY TODAY, AND AFTER L1")
    out.append(box(12, 32, 330, height - 44))
    out.append(text(24, 56, "Today, at v0.12.0", size=TITLE, weight=700, fill=INK))
    out += tree(24, 84, today, 132)
    out.append(box(356, 32, 332, height - 44, dashed=True))
    out.append(text(368, 56, "After step L1", size=TITLE, weight=700, fill=INK))
    out += tree(368, 84, target, 132)
    note_y = 84 + len(target) * 21 + 10
    out += lines(
        368,
        note_y,
        ["miri_framework stays a", "second package: core's", "outside half (D13)"],
    )
    out.append("</svg>")
    return "\n".join(out)


STEP_W: Final[int] = 74


def _step(x: float, y: float, name: str, days: str, dashed: bool) -> list[str]:
    """One step: its name and its size.

    Args:
        x: Left.
        y: Top.
        name: The step's name.
        days: Its size in days.
        dashed: Draw it dashed, for a step that waits on someone else.

    Returns:
        The SVG elements.
    """
    return [
        box(x, y, STEP_W, 52, dashed=dashed),
        text(
            x + STEP_W / 2,
            y + 22,
            name,
            weight=700,
            fill=INK,
            anchor="middle",
            family=MONO,
        ),
        text(x + STEP_W / 2, y + 42, days, anchor="middle"),
    ]


def order() -> str:
    """Figure 4: the steps in order, and who each wait ends for.

    Returns:
        The SVG document.
    """
    out = head(392, "o")
    lanes = [
        (
            "JUDGE FIRST · 14 TO 20 DAYS",
            [
                ("J0", "0.5", False),
                ("J1", "1.5–2", False),
                ("J2", "1.5–2", False),
                ("J3", "3–4", False),
                ("J4", "3–5", False),
                ("J5", "3–4", True),
                ("J6", "1–1.5", False),
                ("J7", "0.5–1", False),
            ],
        ),
        (
            "THE CONTRACT · 6 TO 7.5 DAYS",
            [
                ("C1", "0.5", True),
                ("C2", "1–1.5", False),
                ("C3", "1.5–2", False),
                ("C4", "0.5", False),
                ("B1", "1", False),
                ("M1", "0.5–1", False),
                ("X1", "1", False),
            ],
        ),
        ("THE LAYOUT · AFTER 0.14.0", [("L1", "6.5–9", True)]),
    ]
    y = 0
    for name, steps in lanes:
        out += band(y, 100, name)
        for index, (step, days, dashed) in enumerate(steps):
            out += _step(12 + index * (STEP_W + 10), y + 34, step, days, dashed)
        y += 110
    out += lines(
        12,
        y + 20,
        [
            "Dashed: waits on someone else. J5's family waits on arghos's T1 draft;",
            "C1 on the standard accepting the next describe schema; L1 on release 0.14.0.",
        ],
    )
    out.append("</svg>")
    return "\n".join(out)


FIGURES: Final[dict[str, Callable[[], str]]] = {
    "1-judge.svg": judge,
    "2-trust.svg": trust,
    "3-layout.svg": layout,
    "4-order.svg": order,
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
