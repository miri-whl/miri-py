"""Draw a rule's call path, from the `diagram` in its YAML, as an SVG image.

A diagram follows the bug a rule stops: from the line the rule flags, along
the calls the bad value travels, to the place it breaks, and then the fix.
Its nodes sit in rows, top to bottom. Each node is a few lines of code and a
note on what happens there. Each edge is a step the value takes, a call or a
return, labelled with the value.

The SVG is text, so the freshness test compares it like the pages, and it
shows on a code host, in the docs site and beside the page in the wheel. The
layout is computed, not measured: the code face is monospaced, and a note's
width is estimated from its length. `rule_docs.py` reads the YAML and calls
`render_svg`.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from enum import StrEnum
from html import escape
from typing import Final

WIDTH: Final[int] = 760
MARGIN: Final[int] = 16
COLUMN_GAP: Final[int] = 28
ROW_GAP: Final[int] = 50
FIX_GAP: Final[int] = 34
PAD: Final[int] = 11
CODE_SIZE: Final[float] = 12
NOTE_SIZE: Final[float] = 12
LABEL_SIZE: Final[float] = 11.5
HEADING_SIZE: Final[float] = 13
CODE_LINE: Final[int] = 16
NOTE_LINE: Final[int] = 15
NOTE_GAP: Final[int] = 6
FIRST_BASELINE: Final[int] = 11
#: Width of one character of the code face at CODE_SIZE.
CODE_CHAR: Final[float] = 7.25
#: Average width of one character of the note face at NOTE_SIZE.
NOTE_CHAR: Final[float] = 6.7
#: How far a label sits from its arrow, and its baseline below that point.
LABEL_OFFSET: Final[float] = 12
LABEL_BASELINE: Final[float] = 4
NBSP: Final[str] = "\u00a0"
FIX_HEADING: Final[str] = "The fix"

SANS: Final[str] = "-apple-system,Helvetica,Arial,sans-serif"
MONO: Final[str] = "Menlo,Consolas,monospace"
INK: Final[str] = "#1d1d1f"
BODY: Final[str] = "#4a4f5c"
EDGE: Final[str] = "#6b7080"
PAPER: Final[str] = "#ffffff"


class Tone(StrEnum):
    """How a node is drawn, and what it stands for in the call path."""

    PLAIN = "plain"
    FINDING = "finding"
    BUG = "bug"
    FIX = "fix"


@dataclass(frozen=True)
class Colours:
    """A tone's colours.

    Attributes:
        stroke: The box's outline.
        fill: The box's background.
        note: The note's text.
    """

    stroke: str
    fill: str
    note: str


#: Grey for a step on the way, amber for the line the rule flags, red where
#: the bug surfaces and green for the fix. The bug box is white inside a red
#: border, because a pale fill of red reads as pink.
PALETTE: Final[dict[Tone, Colours]] = {
    Tone.PLAIN: Colours(stroke="#d3d5dc", fill="#f5f5f7", note=BODY),
    Tone.FINDING: Colours(stroke="#b9852a", fill="#fbf6ec", note="#7a5410"),
    Tone.BUG: Colours(stroke="#c8102e", fill=PAPER, note="#c8102e"),
    Tone.FIX: Colours(stroke="#2d7a4f", fill="#eef7f1", note="#2d7a4f"),
}


class DiagramError(Exception):
    """A diagram that can't be drawn as written."""


@dataclass(frozen=True)
class DiagramNode:
    """A place in the call path.

    Attributes:
        key: The name the diagram's calls use for it.
        row: Its row, counted from the top; a row's nodes share its width.
        code: The code at this place, one or more lines.
        note: What happens here, in a sentence or two.
        tone: What the node stands for.
    """

    key: str
    row: int
    code: str
    note: str
    tone: Tone = Tone.PLAIN


@dataclass(frozen=True)
class DiagramCall:
    """A step the value takes from one node to the next: a call or a return.

    Attributes:
        source: The key of the node the value leaves.
        target: The key of the node it reaches.
        passes: The value, shown on the arrow.
    """

    source: str
    target: str
    passes: str = ""


@dataclass(frozen=True)
class Diagram:
    """A rule's call path, from the finding to the bug, and the fix.

    Attributes:
        nodes: The places, in the order the YAML lists them.
        calls: The calls between them.
    """

    nodes: tuple[DiagramNode, ...]
    calls: tuple[DiagramCall, ...]

    def of_tone(self, tone: Tone) -> tuple[DiagramNode, ...]:
        """The nodes drawn in one tone.

        Args:
            tone: The tone.

        Returns:
            Those nodes, in the YAML's order.
        """
        return tuple(node for node in self.nodes if node.tone is tone)


@dataclass(frozen=True)
class Box:
    """A node with its place on the canvas.

    Attributes:
        node: The node.
        x: The left edge.
        y: The top edge.
        width: The box's width.
        height: The box's height.
    """

    node: DiagramNode
    x: float
    y: float
    width: float
    height: float


def check_diagram(diagram: Diagram, where: str) -> None:
    """Say why a diagram can't stand for its rule, if it can't.

    A diagram has one node the rule flags, one where the bug surfaces, and
    one fix. Every call joins two of its nodes, and every line of code fits
    its box.

    Args:
        diagram: The diagram.
        where: The rule file, for the error message.

    Raises:
        DiagramError: The diagram breaks one of those conditions.
    """
    for tone in (Tone.FINDING, Tone.BUG, Tone.FIX):
        if len(diagram.of_tone(tone)) != 1:
            raise DiagramError(f"{where}: a diagram needs exactly one `{tone}` node")
    keys = {node.key for node in diagram.nodes}
    for call in diagram.calls:
        if call.source not in keys or call.target not in keys:
            raise DiagramError(
                f"{where}: the call {call.source} -> {call.target} names a node "
                "the diagram doesn't have"
            )
    for box in _place(diagram):
        room = int((box.width - 2 * PAD) / CODE_CHAR)
        for line in box.node.code.splitlines():
            if len(line) > room:
                raise DiagramError(
                    f"{where}: the line `{line.strip()}` in node {box.node.key} is "
                    f"{len(line)} characters; its box holds {room}"
                )


def render_svg(diagram: Diagram, title: str) -> str:
    """Draw the call path as one SVG document.

    Args:
        diagram: The diagram, as `check_diagram` accepts it.
        title: The image's accessible name.

    Returns:
        The SVG, ending in one newline.
    """
    boxes = _place(diagram)
    by_key = {box.node.key: box for box in boxes}
    parts = [f"<title>{escape(title)}</title>"]
    for call in diagram.calls:
        parts.extend(_draw_call(call, by_key))
    for box in boxes:
        if box.node.tone is Tone.FIX:
            parts.append(
                _text(
                    box.x,
                    box.y - 8,
                    FIX_HEADING,
                    size=HEADING_SIZE,
                    fill=PALETTE[Tone.FIX].note,
                    font=SANS,
                    weight=700,
                )
            )
        parts.extend(_draw_node(box))
    height = max(box.y + box.height for box in boxes) + MARGIN
    marker = (
        '<marker id="call" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" '
        'markerHeight="7" orient="auto-start-reverse"><path d="M0,0 L10,5 L0,10 z" '
        f'fill="{EDGE}"/></marker>'
    )
    head = (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        f'<svg viewBox="0 0 {WIDTH} {height:g}" width="{WIDTH}" height="{height:g}" '
        f'xmlns="http://www.w3.org/2000/svg" role="img" font-family="{SANS}">\n'
        f'  <rect width="{WIDTH}" height="{height:g}" fill="{PAPER}"/>\n'
        f"  <defs>{marker}</defs>\n"
    )
    return head + "".join(f"  {part}\n" for part in parts) + "</svg>\n"


def wrap(text: str, width: int) -> list[str]:
    """Split text into lines of at most `width` characters, at spaces.

    Args:
        text: The text.
        width: The most characters a line holds; a longer word stands alone.

    Returns:
        The lines.
    """
    lines: list[str] = []
    line = ""
    for word in text.split():
        if line and len(line) + 1 + len(word) > width:
            lines.append(line)
            line = word
            continue
        line = f"{line} {word}" if line else word
    if line:
        lines.append(line)
    return lines


def _note_lines(node: DiagramNode, width: float) -> list[str]:
    """A node's note, wrapped to its box.

    Args:
        node: The node.
        width: The box's width.

    Returns:
        The note's lines.
    """
    return wrap(node.note, int((width - 2 * PAD) / NOTE_CHAR))


def _height(node: DiagramNode, width: float) -> float:
    """The height a node's box needs at a given width.

    Args:
        node: The node.
        width: The box's width.

    Returns:
        The height.
    """
    code = len(node.code.splitlines()) * CODE_LINE
    return 2 * PAD + code + NOTE_GAP + len(_note_lines(node, width)) * NOTE_LINE


def _place(diagram: Diagram) -> list[Box]:
    """Lay the nodes out in rows, with the fix below the rest.

    Args:
        diagram: The diagram.

    Returns:
        Each node's box, row by row.
    """
    boxes: list[Box] = []
    top = float(MARGIN)
    for row in sorted({node.row for node in diagram.nodes}):
        members = [node for node in diagram.nodes if node.row == row]
        gaps = COLUMN_GAP * (len(members) - 1)
        width = (WIDTH - 2 * MARGIN - gaps) / len(members)
        if any(node.tone is Tone.FIX for node in members):
            top += FIX_GAP - ROW_GAP + HEADING_SIZE
        height = max(_height(node, width) for node in members)
        for index, node in enumerate(members):
            x = MARGIN + index * (width + COLUMN_GAP)
            boxes.append(Box(node=node, x=x, y=top, width=width, height=height))
        top += height + ROW_GAP
    return boxes


def _draw_node(box: Box) -> list[str]:
    """A node's box, its code and its note.

    Args:
        box: The placed node.

    Returns:
        The SVG elements.
    """
    colours = PALETTE[box.node.tone]
    parts = [
        f'<rect x="{box.x:g}" y="{box.y:g}" width="{box.width:g}" '
        f'height="{box.height:g}" rx="7" fill="{colours.fill}" '
        f'stroke="{colours.stroke}" stroke-width="1.3"/>'
    ]
    y = box.y + PAD + FIRST_BASELINE
    for line in box.node.code.splitlines():
        parts.append(_text(box.x + PAD, y, line, size=CODE_SIZE, fill=INK, font=MONO))
        y += CODE_LINE
    y += NOTE_GAP
    for line in _note_lines(box.node, box.width):
        parts.append(
            _text(box.x + PAD, y, line, size=NOTE_SIZE, fill=colours.note, font=SANS)
        )
        y += NOTE_LINE
    return parts


def _draw_call(call: DiagramCall, boxes: dict[str, Box]) -> list[str]:
    """A step: an arrow from one node's bottom to the next node's top.

    Args:
        call: The step.
        boxes: Every placed node, by key.

    Returns:
        The SVG elements: the arrow, then its label beside it.
    """
    source, target = boxes[call.source], boxes[call.target]
    x1, y1 = source.x + source.width / 2, source.y + source.height
    x2, y2 = target.x + target.width / 2, target.y - 2
    parts = [
        f'<path d="M{x1:g},{y1:g} L{x2:g},{y2:g}" fill="none" stroke="{EDGE}" '
        'stroke-width="1.6" marker-end="url(#call)"/>'
    ]
    if not call.passes:
        return parts
    parts.append(_label(call.passes, x1, y1, x2, y2))
    return parts


def _label(value: str, x1: float, y1: float, x2: float, y2: float) -> str:
    """An arrow's label, set beside the arrow so it never crosses the line.

    The label sits off the arrow's middle, along the side the line leans away
    from: to the right of a straight or left-leaning arrow, reading rightward,
    and to the left of a right-leaning one, reading leftward. A slanted arrow's
    label is pushed down as well, below the line.

    Args:
        value: The label.
        x1: The arrow's start x.
        y1: The arrow's start y.
        x2: The arrow's end x.
        y2: The arrow's end y.

    Returns:
        The text element.
    """
    dx, dy = x2 - x1, y2 - y1
    length = math.hypot(dx, dy) or 1.0
    middle_x, middle_y = (x1 + x2) / 2, (y1 + y2) / 2
    if dx > 0:
        normal_x, normal_y, anchor = -dy / length, dx / length, "end"
    else:
        normal_x, normal_y, anchor = dy / length, -dx / length, "start"
    x = middle_x + normal_x * LABEL_OFFSET
    y = middle_y + normal_y * LABEL_OFFSET + LABEL_BASELINE
    return _text(x, y, value, size=LABEL_SIZE, fill=EDGE, font=MONO, anchor=anchor)


def _text(
    x: float,
    y: float,
    value: str,
    *,
    size: float,
    fill: str,
    font: str,
    weight: int = 400,
    anchor: str = "start",
) -> str:
    """One SVG text element.

    SVG collapses runs of spaces, so the code face's spaces are written as
    no-break spaces, which keeps the code's indentation.

    Args:
        x: The anchor's x.
        y: The baseline's y.
        value: The text.
        size: The font size.
        fill: The text colour.
        font: The font family.
        weight: The font weight.
        anchor: `start`, `middle` or `end`.

    Returns:
        The element.
    """
    kept = value.replace(" ", NBSP) if font == MONO else value
    return (
        f'<text x="{x:g}" y="{y:g}" font-size="{size:g}" font-weight="{weight}" '
        f'fill="{fill}" text-anchor="{anchor}" font-family="{font}">'
        f"{escape(kept)}</text>"
    )
