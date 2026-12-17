"""Draw the SVG figures for the MCP write-ups in docs/project/.

The figures are code rather than exported drawings, so a fact that changes
is one edited string and a rerun. Every label is 12.5 px or more in a
700 px drawing, which prints at 9 pt or more in the A4 PDF.

Palette: miri's red accent; on a stage card, green means the CLI does it
today, amber partly or by hand, red is missing, grey does not apply, and
blue names the slice that brings it to MCP.

Run:
    python3 scripts/draw_mcp_figs.py
    poetry run python scripts/render_doc_pdf.py docs/project/mcp-plan.md
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Final

from _mcp_flow_figs import background_run, session, slices, token_check
from _svg_figures import (
    ACCENT,
    BAD,
    CODE_RUN,
    EDGE,
    FONT,
    GOOD,
    INK,
    MONO,
    PILLS,
    TINT,
    TITLE,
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
    Path(__file__).resolve().parent.parent / "docs" / "project" / "mcp-readiness"
)


@dataclass(frozen=True)
class Stage:
    """One card in the lifecycle figure.

    Attributes:
        number: The stage number.
        title: A short name for the stage.
        sub: The command or the caveat under the name.
        pills: (label, palette key) pairs: today, then MCP.
        runs_code: Whether the stage runs the project's own code.
    """

    number: str
    title: str
    sub: str
    pills: tuple[tuple[str, str], ...]
    runs_code: bool = False


def stage_card(x: float, y: float, stage: Stage) -> list[str]:
    """One lifecycle card: number, title, command, then two pills.

    Args:
        x: Left.
        y: Top.
        stage: What the card says.

    Returns:
        The SVG elements.
    """
    edge, width = (CODE_RUN, 1.8) if stage.runs_code else (EDGE, 1.2)
    out = [box(x, y, 210, 72, edge=edge, edge_width=width)]
    out.append(text(x + 10, y + 21, stage.number, 13, 700, ACCENT))
    out.append(
        text(x + 14 + len(stage.number) * 8, y + 21, stage.title, TITLE, 700, INK)
    )
    out.append(text(x + 10, y + 40, stage.sub))
    left = x + 10
    for words, kind in stage.pills:
        drawn, used = pill(left, y + 47, words, kind)
        out += drawn
        left += used + 6
    return out


CLI_OK: Final[tuple[str, str]] = ("CLI", "green")
CLI_PART: Final[tuple[str, str]] = ("CLI part", "amber")
CLI_HAND: Final[tuple[str, str]] = ("CLI by hand", "amber")
CLI_NA: Final[tuple[str, str]] = ("CLI n/a", "grey")
MCP_NA: Final[tuple[str, str]] = ("MCP n/a", "grey")


def mcp(slice_name: str) -> tuple[str, str]:
    """The pill naming the slice that brings a stage to MCP.

    Args:
        slice_name: For example "S1" or "S1, S2".

    Returns:
        The pill's label and palette key.
    """
    return (f"MCP {slice_name}", "plan")


LIFECYCLE: Final[dict[int, list[Stage]]] = {
    28: [
        Stage("1", "Tools and Chrome", "optional; doctor finds them", (CLI_OK, MCP_NA)),
        Stage(
            "2", "Add the plugin", "consumer server, skill, hooks", (CLI_NA, mcp("S3"))
        ),
        Stage(
            "3",
            "Teach the agent",
            "miri-wheels, no producer MCP",
            (CLI_PART, mcp("S3")),
        ),
    ],
    150: [
        Stage(
            "4", "Install in the venv", "release wheel, SHA256SUMS", (CLI_OK, MCP_NA)
        ),
        Stage("5", "Check the setup", "doctor, version", (CLI_OK, mcp("S1"))),
        Stage("6", "Connect a client", "miri serve, planned", (CLI_NA, mcp("S1"))),
    ],
    234: [
        Stage("7", "Scaffold", "init · --force unmarked", (CLI_OK, mcp("S2"))),
    ],
    356: [
        Stage("8", "Write metadata", "generate", (CLI_OK, mcp("S2"))),
        Stage("9", "Validate", "--fix-auto has no plan", (CLI_OK, mcp("S1, S2"))),
        Stage(
            "10",
            "Build the wheel",
            "build · runs the backend",
            (CLI_OK, mcp("S2")),
            True,
        ),
    ],
    440: [
        Stage(
            "11", "Score", "score · --execute runs code", (CLI_OK, mcp("S1, S2")), True
        ),
        Stage(
            "12",
            "Analyze the source",
            "analyze-code · outside tools",
            (CLI_OK, mcp("S1")),
        ),
        Stage(
            "13", "Gate a release", "--fail-on, --previous-release", (CLI_OK, mcp("S1"))
        ),
    ],
    524: [
        Stage(
            "14", "Read the results", "a JSON, HTML or PDF file", (CLI_HAND, mcp("S2"))
        ),
    ],
    668: [
        Stage(
            "15",
            "Read a dependency",
            "consume; miri mcp, 8 tools",
            (CLI_OK, ("MCP today", "green")),
        ),
        Stage(
            "16",
            "Flag risky edits",
            "plugin hooks: miri trigger",
            (("hooks today", "green"),),
        ),
    ],
    790: [
        Stage(
            "17", "Stay current", "check-update · plugin drift", (CLI_PART, mcp("S1"))
        ),
        Stage("18", "Clean up", "by hand: dist/, reports", (CLI_HAND, MCP_NA)),
        Stage("19", "Uninstall", "pip and plugin uninstall", (CLI_OK, MCP_NA)),
    ],
}


def lifecycle() -> str:
    """Figure: nineteen stages in five phases, marked for the CLI and MCP.

    Returns:
        The SVG document.
    """
    m = "lc"
    cols = (20, 246, 472)
    out = head(874, m)
    out += band(0, 112, "A · ONCE PER MACHINE")
    out += band(122, 196, "B · ONCE PER PROJECT")
    out += band(328, 302, "C · THE PRODUCER LOOP")
    out += band(640, 112, "D · THE CONSUMER SIDE · EXISTS")
    out += band(762, 112, "E · WIND DOWN")
    for y, stages in LIFECYCLE.items():
        for col, stage in zip(cols, stages, strict=False):
            out += stage_card(col, y, stage)
        for left in range(len(stages) - 1):
            out.append(arrow(f"M{cols[left] + 210},{y + 36} H{cols[left + 1] - 2}", m))
    out.append(arrow("M577,100 V116 H125 V148", m))
    out.append(arrow("M577,222 V228 H125 V232", m))
    out.append(arrow("M125,306 V354", m))
    out.append(arrow("M577,428 V434 H125 V438", m))
    out.append(arrow("M577,512 V518 H125 V522", m))
    out.append(arrow("M125,596 V666", m))
    out.append(text(133, 652, "the wheel ships; a consumer installs it", weight=600))
    out.append(arrow("M351,740 V756 H125 V788", m))
    out.append(arrow("M20,560 H10 V392 H18", m, accent=True, dashed=True))
    out.append(
        text(
            246, 552, "dashed: the loop runs again after each", weight=600, fill=ACCENT
        )
    )
    out.append(
        text(246, 570, "fix, until the score clears the gate", weight=600, fill=ACCENT)
    )
    out.append("</svg>")
    return "\n".join(out) + "\n"


def where() -> str:
    """Figure: the machine, the project and the wheel, with what each holds.

    Returns:
        The SVG document.
    """
    m = "wh"
    out = head(590, m)
    out += band(0, 150, "THE MACHINE · ONCE")
    machine = [
        ("Chrome", ["prints score's", "PDF report; only", "for --format pdf"], False),
        (
            "Analysis tools",
            ["flake8, mypy, bandit", "and others on PATH;", "analyze-code runs them"],
            False,
        ),
        (
            "Claude Code plugin",
            ["miri@miri: consumer", "server, skill, hooks;", "S3 adds the producer"],
            False,
        ),
        (
            "MCP client entry",
            ["miri serve -C PATH", "one entry, one server,", "one project · S1"],
            True,
        ),
    ]
    for index, (title, rows, planned) in enumerate(machine):
        x = 12 + index * 172
        out.append(
            box(
                x,
                28,
                160,
                110,
                dashed=planned,
                fill=TINT if planned else "#ffffff",
                edge=ACCENT if planned else EDGE,
            )
        )
        out.append(text(x + 10, 50, title, TITLE, 700, ACCENT if planned else INK))
        out += lines(x + 10, 72, rows)
    out += band(162, 268, "THE PROJECT · ONE PER PACKAGE")
    out.append(box(12, 190, 676, 228))
    out += tree(
        24,
        214,
        [
            ("pyproject.toml", "name, version, build backend"),
            (".venv/", "miri, beside the packages it reports on"),
            ("src/<pkg>/", "your code"),
            ("src/<pkg>/agent-metadata/", "generate writes it; the wheel ships it"),
            ("src/<pkg>/_miri.py", "the discovery API, also from generate"),
            ("src/<pkg>/examples/, docs/", "init scaffolds them"),
            ("dist/", "wheels from build"),
            ("report.json, .html, .pdf", "wherever score -o puts it"),
        ],
        222,
    )
    out.append(
        text(
            24,
            400,
            "Each command takes a path in here. The server will serve one such folder.",
            weight=600,
            fill=ACCENT,
        )
    )
    out += band(442, 148, "THE WHEEL AND WHO READS IT")
    out.append(arrow("M350,418 V470", m))
    out.append(text(358, 452, "build", weight=600))
    out.append(box(12, 472, 330, 104))
    out.append(text(24, 496, "The built wheel", TITLE, 700, INK))
    out += lines(
        24,
        518,
        [
            "agent-metadata/*.json inside it;",
            "--attest adds a self-issued",
            "conformance statement",
        ],
    )
    out.append(box(358, 472, 330, 104))
    out.append(text(370, 496, "A consumer's venv", TITLE, 700, INK))
    out += lines(
        370,
        518,
        [
            "the wheel installed beside miri;",
            "miri mcp and the hooks read it",
            "from there, never from PATH",
        ],
    )
    out.append(arrow("M342,524 H356", m))
    out.append("</svg>")
    return "\n".join(out) + "\n"


def pick() -> str:
    """Figure: how the producer server would choose its project.

    Returns:
        The SVG document.
    """
    m = "pk"
    out = head(392, m)
    out.append(label(12, 18, "FIRST MATCH WINS · PLANNED FOR S1"))
    steps = [
        ("1 · -C PATH given?", "miri serve -C ~/code/pkg", MONO),
        ("2 · CLAUDE_PROJECT_DIR set?", "Claude Code sets it", FONT),
        ("3 · pyproject.toml right here?", "the current folder", FONT),
    ]
    for index, (question, example, family) in enumerate(steps):
        y = 32 + index * 92
        out.append(box(12, y, 270, 60))
        out.append(text(24, y + 24, question, TITLE, 700, INK))
        out.append(text(24, y + 46, example, family=family))
        out.append(arrow(f"M282,{y + 30} H318", m))
        out.append(text(290, y + 22, "yes", weight=600))
        if index < len(steps) - 1:
            out.append(arrow(f"M147,{y + 60} V{y + 90}", m))
            out.append(text(154, y + 80, "no", weight=600))
    out.append(arrow("M147,276 V310", m))
    out.append(text(154, 298, "no", weight=600))
    out.append(box(12, 312, 270, 66, fill=BAD[0], edge=BAD[1]))
    out.append(text(24, 336, "No project: an error", TITLE, 700, PILLS["red"][1]))
    out.append(text(24, 358, "it names the three ways"))
    out.append(box(320, 32, 140, 244, fill=GOOD[0], edge=GOOD[1]))
    out.append(
        text(390, 60, "Use that folder", TITLE, 700, PILLS["green"][1], "middle")
    )
    out += lines(
        332,
        92,
        [
            "It must hold a",
            "pyproject.toml.",
            "Every path a tool",
            "takes must stay",
            "inside it.",
        ],
    )
    out.append(box(478, 32, 210, 132, fill="#fafafb"))
    out.append(text(490, 56, "The CLI", TITLE, 700, INK))
    out += lines(
        490,
        80,
        [
            "takes a path on every",
            "command: PACKAGE_PATH,",
            "WHEEL_PATH or",
            "--project-path",
        ],
    )
    out.append(box(478, 178, 210, 200, dashed=True, fill=TINT, edge=ACCENT))
    out.append(text(490, 202, "The server · S1", TITLE, 700, ACCENT))
    out += lines(
        490,
        226,
        [
            "decides once, at start,",
            "and serves that folder",
            "until it stops. The",
            "consumer launcher",
            "already reads",
            "CLAUDE_PROJECT_DIR",
            "the same way.",
        ],
    )
    out.append("</svg>")
    return "\n".join(out) + "\n"


def one_path() -> str:
    """Figure: two front ends over one service layer, over the domain.

    Returns:
        The SVG document.
    """
    m = "op"
    out = head(486, m)
    out += band(0, 172, "FRONT ENDS")
    out.append(box(12, 30, 200, 130))
    out.append(text(24, 54, "The CLI · today", TITLE, 700, INK))
    out.append(text(24, 76, "cli/", weight=600, fill=INK, family=MONO))
    out += lines(
        24, 98, ["Click parses; Rich", "prints; a ServiceError", "becomes an exit code"]
    )
    out.append(box(228, 30, 200, 130, dashed=True, fill=TINT, edge=ACCENT))
    out.append(text(240, 54, "Producer server · S1", TITLE, 700, ACCENT))
    out.append(text(240, 76, "server/", weight=600, fill=INK, family=MONO))
    out += lines(
        240, 98, ["tool table; app.py is", "the one module that", "imports the MCP SDK"]
    )
    out.append(box(444, 30, 244, 130, fill="#fafafb"))
    out.append(text(456, 54, "Consumer server · today", TITLE, 700, INK))
    out.append(text(456, 76, "miri mcp", weight=600, fill=INK, family=MONO))
    out += lines(
        456,
        98,
        ["read-only, eight tools", "over installed wheels;", "unchanged by this plan"],
    )
    out += band(184, 162, "SERVICE · S1")
    out.append(arrow("M112,160 V206", m, accent=True))
    out.append(text(120, 188, "consent: --yes", weight=600, fill=ACCENT, family=MONO))
    out.append(arrow("M328,160 V206", m, accent=True))
    out.append(text(336, 188, "consent: a token", weight=600, fill=ACCENT, family=MONO))
    out.append(box(12, 208, 420, 126, dashed=True, fill=TINT, edge=ACCENT))
    out.append(text(24, 230, "service/", weight=600, fill=INK, family=MONO))
    out.append(text(100, 230, "one function per command", weight=700, fill=INK))
    out += lines(
        24,
        252,
        [
            "typed arguments in, the --json payload out,",
            "a ServiceError with an ErrorCode on failure;",
            "one consent gate for every write or code run;",
            "never prints, prompts or exits.",
        ],
    )
    out.append(text(564, 262, "calls miri_framework"))
    out.append(text(564, 281, "directly, as today"))
    out += band(358, 128, "DOMAIN · TODAY")
    out.append(arrow("M556,160 V384", m, dashed=True))
    out.append(arrow("M222,334 V384", m, accent=True))
    out.append(box(12, 386, 676, 40))
    out.append(
        text(
            24,
            411,
            "core/   linter/   builders/   parsers/   miri_framework",
            weight=600,
            fill=INK,
            family=MONO,
        )
    )
    out.append(
        text(
            24,
            452,
            "Imports neither front end today. A layer test keeps cli/ and server/ apart,",
        )
    )
    out.append(text(24, 471, "and keeps service/ from importing either."))
    out.append("</svg>")
    return "\n".join(out) + "\n"


FIGURES: Final[dict[str, Callable[[], str]]] = {
    "one-path.svg": one_path,
    "lifecycle.svg": lifecycle,
    "where-things-live.svg": where,
    "project-pick.svg": pick,
    "session.svg": session,
    "token-check.svg": token_check,
    "background-run.svg": background_run,
    "slices.svg": slices,
}


def main() -> None:
    """Write every figure beside the pages that use it."""
    OUT.mkdir(parents=True, exist_ok=True)
    for name, draw in FIGURES.items():
        (OUT / name).write_text(draw(), encoding="utf-8")
    print("drew", ", ".join(FIGURES))


if __name__ == "__main__":
    main()
