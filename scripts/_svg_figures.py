"""Drawing primitives for the hand-built SVG figures in docs/project/.

`draw_mcp_figs.py` composes the figures from these. Every label is 12.5 px
or more in a 700 px drawing, which prints at 9 pt or more in the A4 PDF.
"""

from __future__ import annotations

from html import escape
from typing import Final

W: Final[int] = 700
INK: Final[str] = "#1d1d1f"
SUB: Final[str] = "#4a4f5c"
LINE: Final[str] = "#6b7080"
ACCENT: Final[str] = "#c8102e"
BAND: Final[str] = "#f5f5f7"
EDGE: Final[str] = "#d3d5dc"
TINT: Final[str] = "#fdf3f4"
CODE_RUN: Final[str] = "#b26b12"
FONT: Final[str] = "-apple-system,Helvetica,Arial,sans-serif"
MONO: Final[str] = "Menlo,Consolas,monospace"
SIZE: Final[float] = 12.5
TITLE: Final[float] = 14.5
ROW: Final[int] = 19
BOLD_CHAR: Final[float] = 7.4  # one bold 12.5 px character, roughly
PILLS: Final[dict[str, tuple[str, str]]] = {
    "green": ("#e3f2e8", "#25693f"),
    "amber": ("#fbeed6", "#8f540a"),
    "red": ("#f9e1df", "#a82c27"),
    "grey": ("#eceef2", "#5f6675"),
    "plan": ("#e6eefb", "#2d4f86"),
}
GOOD: Final[tuple[str, str]] = ("#eef7f1", "#9fcfb1")
BAD: Final[tuple[str, str]] = ("#fbeeee", "#e0b4b1")


def head(height: int, marker: str) -> list[str]:
    """The opening of an SVG with a white ground and two arrowheads.

    Args:
        height: The drawing's height in pixels.
        marker: A prefix for the arrowhead ids, unique per figure.

    Returns:
        The opening lines.
    """
    arrowhead = (
        '<marker id="{id}" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" '
        'markerHeight="7" orient="auto-start-reverse">'
        '<path d="M0,0 L10,5 L0,10 z" fill="{fill}"/></marker>'
    )
    return [
        '<?xml version="1.0" encoding="UTF-8"?>',
        f'<svg viewBox="0 0 {W} {height}" width="{W}" height="{height}" '
        f'xmlns="http://www.w3.org/2000/svg" font-family="{FONT}">',
        f'  <rect width="{W}" height="{height}" fill="#ffffff"/>',
        "  <defs>",
        "    " + arrowhead.format(id=marker, fill=LINE),
        "    " + arrowhead.format(id=f"{marker}a", fill=ACCENT),
        "  </defs>",
    ]


def text(
    x: float,
    y: float,
    words: str,
    size: float = SIZE,
    weight: int = 400,
    fill: str = SUB,
    anchor: str = "start",
    family: str = FONT,
) -> str:
    """One line of text.

    Args:
        x: Anchor x.
        y: Baseline y.
        words: The text, escaped here.
        size: Font size in pixels.
        weight: Font weight.
        fill: Text colour.
        anchor: start, middle or end.
        family: Font family.

    Returns:
        The SVG element.
    """
    return (
        f'  <text x="{x}" y="{y}" font-size="{size}" font-weight="{weight}" '
        f'fill="{fill}" text-anchor="{anchor}" font-family="{family}">'
        f"{escape(words)}</text>"
    )


def lines(x: float, y: float, rows: list[str], fill: str = SUB) -> list[str]:
    """Several lines of body text, one row apart.

    Args:
        x: Left edge.
        y: Baseline of the first line.
        rows: The lines.
        fill: Text colour.

    Returns:
        The SVG elements.
    """
    return [text(x, y + index * ROW, row, fill=fill) for index, row in enumerate(rows)]


def label(x: float, y: float, words: str, anchor: str = "start") -> str:
    """A band or box label in the accent, spaced capitals.

    Args:
        x: Anchor x.
        y: Baseline y.
        words: The label.
        anchor: start or end.

    Returns:
        The SVG element.
    """
    return (
        f'  <text x="{x}" y="{y}" font-size="{SIZE}" font-weight="700" fill="{ACCENT}" '
        f'text-anchor="{anchor}" letter-spacing=".06em">{escape(words)}</text>'
    )


def band(y: float, height: float, name: str) -> list[str]:
    """A full-width grey band with its name at the right.

    Args:
        y: Top.
        height: Height.
        name: The band's name.

    Returns:
        The SVG elements.
    """
    return [
        f'  <rect x="2" y="{y}" width="{W - 4}" height="{height}" rx="8" fill="{BAND}"/>',
        label(W - 14, y + 19, name, "end"),
    ]


def box(
    x: float,
    y: float,
    w: float,
    h: float,
    dashed: bool = False,
    fill: str = "#ffffff",
    edge: str = EDGE,
    edge_width: float = 1.3,
) -> str:
    """A rounded rectangle.

    Args:
        x: Left.
        y: Top.
        w: Width.
        h: Height.
        dashed: Draw the edge dashed, for something planned.
        fill: Fill colour.
        edge: Edge colour.
        edge_width: Edge width.

    Returns:
        The SVG element.
    """
    dash = ' stroke-dasharray="6 4"' if dashed else ""
    return (
        f'  <rect x="{x}" y="{y}" width="{w}" height="{h}" rx="7" fill="{fill}" '
        f'stroke="{edge}" stroke-width="{edge_width}"{dash}/>'
    )


def arrow(path: str, marker: str, accent: bool = False, dashed: bool = False) -> str:
    """A line with an arrowhead.

    Args:
        path: The SVG path data.
        marker: The figure's marker prefix.
        accent: Draw it in the accent colour.
        dashed: Draw it dashed.

    Returns:
        The SVG element.
    """
    colour, end = (ACCENT, f"{marker}a") if accent else (LINE, marker)
    dash = ' stroke-dasharray="6 4"' if dashed else ""
    return (
        f'  <path d="{path}" fill="none" stroke="{colour}" stroke-width="1.6"'
        f'{dash} marker-end="url(#{end})"/>'
    )


def pill(x: float, y: float, words: str, kind: str) -> tuple[list[str], float]:
    """A rounded status pill.

    Args:
        x: Left.
        y: Top.
        words: The pill's text.
        kind: A key of PILLS.

    Returns:
        The SVG elements and the pill's width.
    """
    fill, ink = PILLS[kind]
    width = round(len(words) * BOLD_CHAR + 16)
    return (
        [
            f'  <rect x="{x}" y="{y}" width="{width}" height="19" rx="9.5" fill="{fill}"/>',
            text(x + width / 2, y + 14, words, weight=700, fill=ink, anchor="middle"),
        ],
        width,
    )


def tree(
    x: float, y: float, rows: list[tuple[str, str]], name_width: float
) -> list[str]:
    """A two-column listing: a path in mono, then what it holds.

    Args:
        x: Left edge.
        y: Baseline of the first row.
        rows: (path, meaning) pairs.
        name_width: Width of the path column.

    Returns:
        The SVG elements.
    """
    out = []
    for index, (name, meaning) in enumerate(rows):
        line = y + index * 21
        out.append(text(x, line, name, weight=600, fill=INK, family=MONO))
        out.append(text(x + name_width, line, meaning))
    return out
