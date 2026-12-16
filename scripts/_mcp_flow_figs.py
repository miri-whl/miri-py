"""The flow figures for docs/project/mcp-plan.md: figures 5 to 8.

A sequence of MCP calls, the confirm-token checks, the states of a
background run, and the slices in order. `draw_mcp_figs.py` writes them.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Final

from _svg_figures import (
    ACCENT,
    BAD,
    BAND,
    EDGE,
    FONT,
    GOOD,
    INK,
    MONO,
    PILLS,
    ROW,
    SUB,
    TINT,
    TITLE,
    arrow,
    box,
    head,
    lines,
    text,
)


@dataclass(frozen=True)
class Message:
    """One arrow in the sequence figure.

    Attributes:
        start: The sending lifeline's x.
        end: The receiving lifeline's x.
        words: The label above the arrow.
        reply: Whether it is an answer, drawn dashed.
        code: Whether the label is a tool call, set in mono.
    """

    start: float
    end: float
    words: str
    reply: bool = False
    code: bool = False


PERSON: Final[float] = 60


AGENT: Final[float] = 250


SERVER: Final[float] = 460


PROJECT: Final[float] = 630


def session() -> str:
    """Figure: score, fix and re-score over MCP, call by call.

    Returns:
        The SVG document.
    """
    m = "ss"
    steps: list[Message | str] = [
        Message(AGENT, SERVER, "score(wheel)", code=True),
        Message(SERVER, AGENT, "report, with first_move", reply=True),
        Message(AGENT, SERVER, "plan_generate()", code=True),
        Message(SERVER, AGENT, "the files, and a token", reply=True),
        Message(AGENT, PERSON, "It writes these files. Go?"),
        Message(PERSON, AGENT, "yes", reply=True),
        Message(AGENT, SERVER, "generate(token)", code=True),
        Message(SERVER, PROJECT, "writes agent-metadata/"),
        Message(SERVER, AGENT, "the files written", reply=True),
        "plan_build and a yes, as above",
        Message(AGENT, SERVER, "build(token)", code=True),
        Message(SERVER, AGENT, "a run id, at once", reply=True),
        Message(SERVER, PROJECT, "runs the build backend"),
        Message(AGENT, SERVER, "run_status(id, wait)", code=True),
        Message(SERVER, AGENT, "done, and the wheel", reply=True),
        Message(AGENT, SERVER, "score(new wheel)", code=True),
        Message(SERVER, AGENT, "the new report", reply=True),
    ]
    top, step = 62, 31
    height = top + len(steps) * step + 24
    out = head(height, m)
    for x, name in (
        (PERSON, "Person"),
        (AGENT, "Agent"),
        (SERVER, "miri serve"),
        (PROJECT, "Project"),
    ):
        out.append(
            box(
                x - 52,
                8,
                104,
                30,
                fill=TINT if name == "miri serve" else "#ffffff",
                edge=ACCENT if name == "miri serve" else EDGE,
            )
        )
        out.append(text(x, 28, name, 13, 700, INK, "middle"))
        out.append(
            f'  <path d="M{x},38 V{height - 8}" stroke="{EDGE}" stroke-width="1.3" '
            'stroke-dasharray="3 4"/>'
        )
    for index, item in enumerate(steps):
        y = top + index * step + 14
        if isinstance(item, str):
            out.append(
                box(AGENT - 10, y - 18, SERVER - AGENT + 20, 26, fill=BAND, edge=EDGE)
            )
            out.append(text((AGENT + SERVER) / 2, y, item, anchor="middle"))
            continue
        tip = item.end - 4 if item.end > item.start else item.end + 4
        out.append(
            arrow(
                f"M{item.start},{y} H{tip}", m, accent=not item.reply, dashed=item.reply
            )
        )
        out.append(
            text(
                (item.start + item.end) / 2,
                y - 6,
                item.words,
                weight=600,
                fill=INK if item.code else SUB,
                anchor="middle",
                family=MONO if item.code else FONT,
            )
        )
    out.append("</svg>")
    return "\n".join(out) + "\n"


def token_check() -> str:
    """Figure: the checks a gated tool makes before it starts.

    Returns:
        The SVG document.
    """
    m = "tk"
    out = head(500, m)
    centre, left, width = 175, 25, 300
    out.append(box(left, 10, width, 40, fill=BAND))
    out.append(
        text(
            centre,
            35,
            "build(..., token)",
            weight=600,
            fill=INK,
            anchor="middle",
            family=MONO,
        )
    )
    questions = [
        (82, ["Another gated run going?"]),
        (166, ["Signed by this server, for this", "tool, under ten minutes ago?"]),
        (262, ["Same arguments, and the", "same plan?"]),
        (358, ["Used before?"]),
    ]
    out.append(arrow(f"M{centre},50 V80", m))
    for index, (y, rows) in enumerate(questions):
        h = 26 + len(rows) * ROW
        out.append(box(left, y, width, h))
        for row, words in enumerate(rows):
            out.append(
                text(centre, y + 23 + row * ROW, words, TITLE, 700, INK, "middle")
            )
        good = "yes" if index in (1, 2) else "no"
        bad = "no" if good == "yes" else "yes"
        next_y = questions[index + 1][0] if index + 1 < len(questions) else 436
        out.append(arrow(f"M{centre},{y + h} V{next_y - 2}", m))
        out.append(text(centre + 8, y + h + 20, good, weight=600))
        mid = y + h / 2
        target = 400
        out.append(arrow(f"M{left + width},{mid} H{target - 2}", m))
        out.append(text(left + width + 10, mid - 6, bad, weight=600))
    out.append(box(400, 70, 288, 70, fill=PILLS["amber"][0], edge="#e2c38f"))
    out.append(text(414, 96, "BUSY, retryable", TITLE, 700, PILLS["amber"][1]))
    out.append(text(414, 118, "try later; the token still works"))
    out.append(box(400, 160, 288, 236, fill=BAD[0], edge=BAD[1]))
    out.append(text(414, 186, "CONFIRMATION_REQUIRED", TITLE, 700, PILLS["red"][1]))
    out += lines(
        414,
        210,
        [
            "call plan_build again, show",
            "the person what it would",
            "touch, and ask again.",
            "",
            "Nothing has been written",
            "or run at this point.",
        ],
    )
    out.append(box(left, 438, width, 50, fill=GOOD[0], edge=GOOD[1]))
    out.append(
        text(
            centre,
            468,
            "Start it; answer its run id",
            TITLE,
            700,
            PILLS["green"][1],
            "middle",
        )
    )
    out.append("</svg>")
    return "\n".join(out) + "\n"


def background_run() -> str:
    """Figure: the states of one background run.

    Returns:
        The SVG document.
    """
    m = "br"
    out = head(330, m)
    out.append(f'  <circle cx="30" cy="130" r="9" fill="{INK}"/>')
    out.append(box(110, 108, 150, 44, fill=TINT, edge=ACCENT))
    out.append(text(185, 136, "running", TITLE, 700, ACCENT, "middle"))
    out.append(arrow("M39,130 H108", m))
    out.append(text(46, 120, "started", weight=600))
    ends = [
        (30, "done", "result written", "green"),
        (108, "failed", "a ServiceError", "red"),
        (186, "cancelled", "cancel_run", "grey"),
    ]
    for y, name, why, kind in ends:
        fill, ink = PILLS[kind]
        mid = y + 22
        out.append(box(500, y, 110, 44, fill=fill, edge=EDGE))
        out.append(text(555, y + 28, name, TITLE, 700, ink, "middle"))
        out.append(arrow(f"M260,130 H320 V{mid} H498", m))
        out.append(text(334, mid - 7, why, weight=600))
        out.append(arrow(f"M610,{mid} H640 V130 H657", m))
    out.append(box(110, 250, 150, 44, fill=PILLS["amber"][0], edge="#e2c38f"))
    out.append(text(185, 278, "refused", TITLE, 700, PILLS["amber"][1], "middle"))
    out.append(arrow("M30,139 V272 H108", m))
    out.append(text(40, 240, "another gated run: BUSY", weight=600))
    out.append(arrow("M260,272 H660 V142", m))
    out.append(
        f'  <circle cx="670" cy="130" r="11" fill="none" stroke="{INK}" stroke-width="1.6"/>'
    )
    out.append(f'  <circle cx="670" cy="130" r="6" fill="{INK}"/>')
    out.append("</svg>")
    return "\n".join(out) + "\n"


def slices() -> str:
    """Figure: the four slices in order.

    Returns:
        The SVG document.
    """
    m = "sl"
    out = head(150, m)
    cards = [
        (
            "Slice 0",
            "the contract",
            ["--json recorded,", "--describe right,", "two stubs deprecated"],
        ),
        (
            "Slice 1",
            "one path",
            ["service/ and the", "layer test; the", "read-only tools"],
        ),
        (
            "Slice 2",
            "gated tools",
            ["plans and tokens,", "background runs,", "paths confined"],
        ),
        (
            "Slice 3",
            "teach the agent",
            ["skill, plugin,", "--print-config,", "docs, hand check"],
        ),
    ]
    for index, (name, what, rows) in enumerate(cards):
        x = 6 + index * 174
        out.append(
            box(
                x,
                10,
                152,
                128,
                fill=TINT if index else "#ffffff",
                edge=ACCENT if index else EDGE,
                dashed=bool(index),
            )
        )
        out.append(text(x + 12, 34, name, 13, 700, ACCENT))
        out.append(text(x + 12, 54, what, TITLE, 700, INK))
        out += lines(x + 12, 78, rows)
        if index < len(cards) - 1:
            out.append(arrow(f"M{x + 152},74 H{x + 172}", m))
    out.append("</svg>")
    return "\n".join(out) + "\n"
