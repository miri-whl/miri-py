"""fixcli: a small CLI that is not miri, for the cli family to judge.

The cli rules once named miri's own commands, so only miri could pass them.
This program has other commands, another name, no Click and its own
declarations file, and the family must judge it from what it says about
itself. Run with `--variant broken` first, it breaks the contract the
rewritten rules read, one way per rule, so the tests can show each rule
fails when it should. Run with `--variant previous`, it is the release
before: its `--describe` still lists the commands this one removed.

Standard library only: the tests start it with the interpreter that runs
them.
"""

from __future__ import annotations

import json
import sys
from dataclasses import dataclass, field
from typing import Final

NAME: Final[str] = "fixcli"
VERSION: Final[str] = "2.3.1"
PREVIOUS_VERSION: Final[str] = "2.2.0"
VARIANT_FLAG: Final[str] = "--variant"
BROKEN: Final[str] = "broken"
PREVIOUS: Final[str] = "previous"
WIRE_VERSION: Final[str] = "1"
EXIT_USAGE: Final[int] = 2
BOLD: Final[str] = "\x1b[1m"
RESET: Final[str] = "\x1b[0m"


@dataclass(frozen=True)
class Command:
    """One command fixcli offers.

    Attributes:
        name: The command.
        summary: One line for help.
        mutating: Whether it changes state.
        destructive: Whether it destroys data.
        options: Its options, beyond --json and --help.
    """

    name: str
    summary: str
    mutating: bool = False
    destructive: bool = False
    options: tuple[str, ...] = field(default=())


COMMANDS: Final[tuple[Command, ...]] = (
    Command("list", "List the items."),
    Command("show", "Show one item."),
    Command("sync", "Write the items to the store.", True, False, ("--dry-run",)),
    Command("purge", "Delete every item.", True, True, ("--dry-run",)),
    Command("check-update", "Say whether a newer release exists."),
    Command("changelog", "Say what changed since a release.", options=("--since",)),
)
#: Surfaces a release removed, and the code each answers with.
REMOVED: Final[dict[str, str]] = {"legacy": "FLAG_REMOVED", "export": "SURFACE_GONE"}


def emit(document: dict[str, object]) -> None:
    """Print one JSON document on stdout.

    Args:
        document: The document.
    """
    print(json.dumps(document, indent=2))


def fail(json_mode: bool, code: str, message: str, broken: bool) -> int:
    """Answer a failure on the right channel.

    Args:
        json_mode: Whether --json was given.
        code: The error code.
        message: What went wrong.
        broken: Whether to break the envelope.

    Returns:
        The exit status.
    """
    if not json_mode:
        print(f"{NAME}: {message}", file=sys.stderr)
        return EXIT_USAGE
    if broken:
        print(f"warning: {message}")
        emit({"ok": False, "error": {"code": "BAD_OPTION", "message": message}})
        return EXIT_USAGE
    emit(
        {
            "schema_version": WIRE_VERSION,
            "ok": False,
            "error": {
                "code": code,
                "message": message,
                "retryable": False,
                "suggestions": [f"{NAME} --help"],
            },
        }
    )
    return EXIT_USAGE


def root_help(broken: bool) -> str:
    """The root help.

    Args:
        broken: Whether to color it.

    Returns:
        The text.
    """
    start, end = (BOLD, RESET) if broken else ("", "")
    rows = "\n".join(f"  {c.name:<13} {c.summary}" for c in COMMANDS)
    return (
        f"{start}Usage:{end} {NAME} [OPTIONS] COMMAND [ARGS]...\n\n"
        "  A small CLI the conformance tests judge.\n\n"
        "Options:\n  --json      One JSON document on stdout.\n"
        "  --describe  Describe fixcli as JSON.\n  --version   Show the version.\n"
        "  --help      Show this message.\n\n"
        f"Commands:\n{rows}"
    )


def command_help(command: Command, broken: bool) -> str:
    """One command's help.

    Args:
        command: The command.
        broken: Whether to print the root's usage and drop --dry-run.

    Returns:
        The text.
    """
    if broken:
        return root_help(broken=False)
    rows = "\n".join(f"  {option}" for option in command.options)
    return f"Usage: {NAME} {command.name} [OPTIONS]\n\nOptions:\n{rows}\n  --help"


#: No OSV ecosystem indexes a generic purl, so fixcli says no source covers
#: it, names the human channel, and queries PyPI for its dependencies only.
SUPPORT: Final[dict[str, str]] = {
    "status": "active",
    "security_policy": "https://fixcli.example/SECURITY.md",
}
DEPENDENCY_SOURCES: Final[list[dict[str, object]]] = [
    {
        "type": "osv",
        "ecosystem": "PyPI",
        "url": "https://api.osv.dev/v1/query",
        "authoritative": False,
    }
]


def describe(variant: str) -> dict[str, object]:
    """The --describe document.

    Args:
        variant: `broken` breaks identity, support, the advisory sources
            and the command marks;
            `previous` is the release before, with its removed commands.

    Returns:
        The document.
    """
    broken = variant == BROKEN
    version = "2.3.0" if broken else VERSION
    if variant == PREVIOUS:
        version = PREVIOUS_VERSION
    commands = (
        (*COMMANDS, *(Command(name, "Removed in 2.3.") for name in REMOVED))
        if variant == PREVIOUS
        else COMMANDS
    )
    return {
        "schema_version": version if broken else WIRE_VERSION,
        "identity": {
            "purl": f"{NAME} {version}" if broken else f"pkg:generic/{NAME}@{version}",
            "version": version,
            "distribution": "private" if broken else "open-source",
        },
        "support": {"status": "eol"} if broken else SUPPORT,
        "advisory_coverage": "none",
        "advisory_sources": [] if broken else DEPENDENCY_SOURCES,
        "commands": [
            {
                "name": c.name,
                "mutating": ("yes" if c.mutating else "no") if broken else c.mutating,
                "destructive": "no" if broken else c.destructive,
                "flags": [{"name": option} for option in c.options],
            }
            for c in commands
        ],
    }


def main(argv: list[str]) -> int:
    """Run fixcli.

    Args:
        argv: The arguments after the program.

    Returns:
        The exit status.
    """
    variant = argv[1] if argv[:1] == [VARIANT_FLAG] and len(argv) > 1 else ""
    broken = variant == BROKEN
    args = argv[2:] if variant else argv
    before, operands = (
        (args[: args.index("--")], args[args.index("--") + 1 :])
        if "--" in args
        else (args, [])
    )
    if broken:
        before, operands = args, []
    json_mode = "--json" in before
    words = [word for word in before if word != "--json"]
    if not words or words[0] == "--help":
        print(root_help(broken))
        return 0
    if words[0] == "--version":
        print(f"This is {NAME}, version {VERSION}." if broken else f"{NAME} {VERSION}")
        return 0
    if words[0] == "--describe":
        emit(describe(variant))
        return 0
    if words[0] in REMOVED and not broken:
        return fail(
            json_mode, REMOVED[words[0]], f"{words[0]} was removed in 2.0", broken
        )
    chosen = next((c for c in COMMANDS if c.name == words[0]), None)
    if chosen is None:
        return fail(json_mode, "VALIDATION", f"no such command {words[0]!r}", broken)
    if "--help" in words[1:]:
        print(command_help(chosen, broken))
        return 0
    unknown = [w for w in words[1:] if w.startswith("-") and w not in chosen.options]
    if broken and json_mode and chosen.name != "list":
        json_mode = False
    if unknown:
        return fail(json_mode, "VALIDATION", f"no such option {unknown[0]!r}", broken)
    if operands:
        return fail(json_mode, "VALIDATION", f"unexpected {operands[0]!r}", broken)
    emit({"schema_version": WIRE_VERSION, "ok": True, "command": chosen.name})
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
