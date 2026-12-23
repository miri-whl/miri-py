"""Hand-built SVG figures for docs/project/shared-layout.md: figures 1 to 4.

Run:  poetry run python scripts/draw_shared_layout_figs.py
Then: poetry run python scripts/render_doc_pdf.py docs/project/shared-layout.md

The figures use the primitives in `_svg_figures.py`, so every label is 12.5 px
or more in a 700 px drawing and prints at 9 pt or more in the A4 PDF.
"""

from __future__ import annotations

import sys
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Final

sys.path.insert(0, str(Path(__file__).resolve().parent))

from _svg_figures import (  # noqa: E402
    ACCENT,
    BAD,
    EDGE,
    GOOD,
    INK,
    PILLS,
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


@dataclass(frozen=True)
class Step:
    """One step in the order figure.

    Attributes:
        name: The step's id, as section 9's table names it.
        days: Its size in working days.
        title: What it does, in a few words.
        waits_on: Who an open step waits on, or an empty string.
    """

    name: str
    days: str
    title: str
    waits_on: str = ""


# Finished steps, drawn green with a tick and this note. Add a step in the commit
# that finishes it, and mark its row in section 9's table in the same commit.
# C1 came with J4b (64f801f): every command in --describe carries uses_model.
DONE: Final[dict[str, str]] = {
    "J0": "done Dec 21",
    "J1": "done Dec 23",
    "J2": "done Dec 23",
    "S1": "done Dec 23",
    "C1": "done Dec 23",
}
# Steps built with work left, drawn amber with what is left. Move one to DONE
# when nothing is.
PART: Final[dict[str, str]] = {
    "J3": "profile open",
    "J4": "5 of 7 parts",
    "J7": "proof open",
}
# A step's box by its state: green is done, amber is partly built.
NODE_BOXES: Final[dict[str, tuple[str, str]]] = {
    "green": ("#f1f8f3", "#9fcfb1"),
    "amber": ("#fdf6ea", "#e2a35c"),
    "plan": ("#ffffff", EDGE),
}
TICK: Final[str] = "\u2713"
STEP_W: Final[int] = 128
STEP_H: Final[int] = 74
COLUMNS: Final[int] = 5
LANES: Final[list[tuple[str, list[Step]]]] = [
    (
        "JUDGE FIRST, IN THE OWNER'S ORDER · 15 TO 21 DAYS",
        [
            Step("J0", "0.5 d", "corrections"),
            Step("J1", "1.5–2 d", "guard the judge"),
            Step("J2", "1.5–2 d", "error codes"),
            Step("J3", "3–4 d", "rules, any CLI"),
            Step("J7", "0.5–1 d", "CI install"),
            Step("S1", "1 d", "standard 0.10.0"),
            Step("J4", "3–5 d", "15 CLI MUSTs"),
            Step("J5", "3–4 d", "MCP checks", "arghos T1"),
            Step("J6", "1–1.5 d", "proposals"),
        ],
    ),
    (
        "THE CONTRACT · 6 TO 7.5 DAYS",
        [
            Step("C1", "0.5 d", "uses_model"),
            Step("C2", "1–1.5 d", "outputSchema"),
            Step("C3", "1.5–2 d", "context server"),
            Step("C4", "0.5 d", "one table"),
            Step("B1", "1 d", "report records"),
            Step("M1", "0.5–1 d", "no model"),
            Step("X1", "1 d", "sandbox profile"),
        ],
    ),
    ("THE LAYOUT · AFTER 0.14.0", [Step("L1", "6.5–9 d", "the layout", "0.14.0")]),
]


def _step(x: float, y: float, step: Step) -> list[str]:
    """One step, in the state DONE and PART give it.

    Args:
        x: Left.
        y: Top.
        step: The step.

    Returns:
        The SVG elements.
    """
    kind, note = "plan", step.waits_on
    if step.name in DONE:
        kind, note = "green", DONE[step.name]
    elif step.name in PART:
        kind, note = "amber", PART[step.name]
    fill, edge = NODE_BOXES[kind]
    out = [
        box(x, y, STEP_W, STEP_H, dashed=bool(step.waits_on), fill=fill, edge=edge),
        text(x + 9, y + 21, f"{step.name} · {step.days}", 13, 700, ACCENT),
        text(x + 9, y + 41, step.title, fill=INK),
    ]
    if kind == "green":
        out.append(text(x + 119, y + 22, TICK, 15, 700, PILLS["green"][1], "end"))
    if note:
        out += pill(x + 8, y + 49, note, kind)[0]
    return out


def order() -> str:
    """Figure 4: the steps in order, and which are done.

    Returns:
        The SVG document.
    """
    out: list[str] = []
    y = top = height = 0
    for name, steps in LANES:
        rows = -(-len(steps) // COLUMNS)
        top, height = y, max(42 + rows * (STEP_H + 12), 136)
        out += band(top, height, name)
        for index, step in enumerate(steps):
            row, column = divmod(index, COLUMNS)
            out += _step(12 + column * 137, top + 30 + row * (STEP_H + 12), step)
        y = top + height + 10
    # The tally and the key sit beside L1, in the last lane's spare width.
    total = sum(len(steps) for _, steps in LANES)
    left = total - len(DONE) - len(PART)
    summary = (
        f"{len(DONE)} of {total} steps done, {len(PART)} built with work open, "
        f"{left} to do"
    )
    out.append(text(160, top + 46, summary, TITLE, 700, ACCENT))
    key = [
        "Green with a tick is done; C1 came with J4b's describe-v2. Amber is",
        "built with work open: J3's --profile, J4's history and interaction",
        "rules, J7's install proof in another owner's CI. Dashed waits on",
        "someone else: J5 on arghos's T1 draft, L1 on release 0.14.0.",
    ]
    out += lines(160, top + 68, key)
    out.append("</svg>")
    return "\n".join(head(top + height + 2, "o") + out)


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
