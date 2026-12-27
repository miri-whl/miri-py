"""fixcli: a small CLI that is not miri, for the cli family to judge.

The cli rules once named miri's own commands, so only miri could pass them.
This program has other commands, another name, no Click and its own
declarations file, and the family must judge it from what it says about
itself. Run with `--variant broken` first, it breaks the contract the
rewritten rules read, one way per rule, so the tests can show each rule
fails when it should. Run with `--variant previous`, it is the release
before: its `--describe` still lists the commands this one removed, each
marked deprecated since 2.2.0, so the removal had its grace period.
`check-update` asks a manifest under `.invalid`, which never resolves, so
behind the network trap the trap sees the request; broken, it answers from
a stale cache all the same. `sync --all` and `sync --mirror` are deprecated,
and using either warns on stderr; broken, the warning goes to stdout, one
flag loses its lifecycle block and the other's block is incomplete and
points at a flag fixcli doesn't have. Each release in `changelog --json`
carries the standard's five categories; broken, the schema and exit-code
categories are missing, and the two removed commands are deprecated in the
very release that removes them.

Standard library only: the tests start it with the interpreter that runs
them.
"""

from __future__ import annotations

import json
import sys
import urllib.request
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
#: Where fixcli looks for its newest release. `.invalid` never resolves, so
#: an unproxied run fails fast and a run behind the trap reaches the trap.
MANIFEST: Final[str] = "https://fixcli.invalid/releases/latest.json"
MANIFEST_TIMEOUT_SECONDS: Final[float] = 3.0
#: Each release, oldest first, with what it added.
HISTORY: Final[tuple[tuple[str, str], ...]] = (
    ("2.0.0", "list and show"),
    ("2.2.0", "sync --dry-run"),
    ("2.3.1", "purge --dry-run"),
)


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
    Command(
        "sync",
        "Write the items to the store.",
        True,
        False,
        ("--dry-run", "--all", "--mirror"),
    ),
    Command("purge", "Delete every item.", True, True, ("--dry-run",)),
    Command("check-update", "Say whether a newer release exists."),
    Command("changelog", "Say what changed since a release.", options=("--since",)),
)
#: Surfaces a release removed, and the code each answers with.
REMOVED: Final[dict[str, str]] = {"legacy": "FLAG_REMOVED", "export": "SURFACE_GONE"}
#: What each removed command's error tells a caller to use instead.
REPLACED: Final[dict[str, str]] = {"legacy": "list", "export": "show"}
#: The release that deprecated the removed commands, and the one that removed them.
REMOVED_DEPRECATED_SINCE: Final[str] = "2.2.0"
REMOVED_RELEASE: Final[str] = "2.3.1"
#: Deprecated flags, each with the lifecycle block --describe gives it.
DEPRECATED: Final[dict[tuple[str, str], dict[str, str]]] = {
    ("sync", "--all"): {
        "status": "deprecated",
        "deprecated_since": "2.2.0",
        "removed_in": "3.0.0",
        "replacement": "sync",
    },
    ("sync", "--mirror"): {
        "status": "deprecated",
        "deprecated_since": "2.3.1",
        "removed_in": "3.0.0",
        "replacement": "show",
    },
}
#: The broken variant's blocks: --all has none, --mirror's is incomplete.
BROKEN_DEPRECATED: Final[dict[tuple[str, str], dict[str, str]]] = {
    ("sync", "--mirror"): {"status": "deprecated", "replacement": "sync --target"},
}


def emit(document: dict[str, object]) -> None:
    """Print one JSON document on stdout.

    Args:
        document: The document.
    """
    print(json.dumps(document, indent=2))


def fail(
    json_mode: bool, code: str, message: str, broken: bool, instead: str = ""
) -> int:
    """Answer a failure on the right channel.

    Args:
        json_mode: Whether --json was given.
        code: The error code.
        message: What went wrong.
        broken: Whether to break the envelope.
        instead: The command to suggest instead; help when empty.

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
                "suggestions": [
                    f"use `{NAME} {instead}` instead" if instead else f"{NAME} --help"
                ],
            },
        }
    )
    return EXIT_USAGE


def newest_release() -> str | None:
    """Ask the manifest for the newest release.

    Returns:
        Its version, or None when the manifest can't be reached.
    """
    try:
        # MANIFEST is a constant https URL, so no scheme comes from input.
        with urllib.request.urlopen(  # noqa: S310
            MANIFEST, timeout=MANIFEST_TIMEOUT_SECONDS
        ) as answer:
            return str(json.load(answer)["version"])
    except (OSError, ValueError, KeyError):
        return None


def check_update(broken: bool) -> dict[str, object]:
    """The check-update answer.

    Args:
        broken: Whether to answer from a stale cache, in the wrong shape.

    Returns:
        The document.
    """
    latest = newest_release()
    if broken:
        return {
            "schema_version": WIRE_VERSION,
            "current": "2.3.0",
            "update_available": False,
            "urgency": "low",
        }
    return {
        "schema_version": WIRE_VERSION,
        "ok": True,
        "command": "check-update",
        "current": VERSION,
        "latest": latest,
        "update_available": None if latest is None else latest != VERSION,
        "urgency": "none",
        "advisories": [],
        "manifest": MANIFEST,
        "install_hint": "pip install --upgrade fixcli",
    }


def release_key(version: str) -> tuple[int, ...]:
    """A version, as numbers to compare.

    Args:
        version: Dotted digits.

    Returns:
        The numbers.
    """
    return tuple(int(part) for part in version.split("."))


def changelog(words: list[str], version: str, broken: bool) -> dict[str, object] | None:
    """The changelog answer.

    Args:
        words: The command and its options.
        version: The release this is.
        broken: Whether to ignore --since.

    Returns:
        The document, or None when --since names no version.
    """
    shipped = [
        (v, added) for v, added in HISTORY if release_key(v) <= release_key(version)
    ]
    if "--since" in words:
        position = words.index("--since") + 1
        since = words[position] if position < len(words) else ""
        if not since.replace(".", "").isdigit():
            return None
        if not broken:
            shipped = [
                (v, a) for v, a in shipped if release_key(v) > release_key(since)
            ]
    return {
        "schema_version": WIRE_VERSION,
        "ok": True,
        "command": "changelog",
        "releases": [release_entry(v, added, broken) for v, added in shipped],
    }


def removed_block(name: str) -> dict[str, str]:
    """The lifecycle block a removed command carried in the release before.

    Args:
        name: The command.

    Returns:
        The block.
    """
    return {
        "status": "deprecated",
        "deprecated_since": REMOVED_DEPRECATED_SINCE,
        "removed_in": REMOVED_RELEASE,
        "replacement": REPLACED[name],
    }


def deprecated_in(version: str, broken: bool) -> list[dict[str, str]]:
    """What a release deprecated, as its changelog entry says.

    Args:
        version: The release.
        broken: Whether to date the removed commands' deprecation to the
            release that removed them.

    Returns:
        One entry per surface.
    """
    blocks = [
        (f"{command} {flag}", block)
        for (command, flag), block in DEPRECATED.items()
        if block["deprecated_since"] == version
    ]
    announced = REMOVED_RELEASE if broken else REMOVED_DEPRECATED_SINCE
    if version == announced:
        blocks.extend((name, removed_block(name)) for name in REMOVED)
    return [
        {
            "surface": surface,
            "deprecated_since": block["deprecated_since"],
            "removed_in": block["removed_in"],
            "replacement": block["replacement"],
        }
        for surface, block in blocks
    ]


def release_entry(version: str, added: str, broken: bool) -> dict[str, object]:
    """One release in the changelog.

    Args:
        version: The release.
        added: What it added.
        broken: Whether to leave out the schema and exit-code categories.

    Returns:
        The entry.
    """
    entry: dict[str, object] = {
        "version": version,
        "added": [added],
        "removed": list(REMOVED) if version == REMOVED_RELEASE else [],
        "deprecated": deprecated_in(version, broken),
    }
    if not broken:
        entry["schema_version_change"] = None
        entry["exit_code_changes"] = []
    return entry


def lifecycle(command: str, flag: str, variant: str, version: str) -> dict[str, str]:
    """A flag's lifecycle block in --describe, if it has one.

    Args:
        command: The command.
        flag: The flag.
        variant: The variant.
        version: The release the document describes; read for `previous`.

    Returns:
        `{"lifecycle": block}`, or nothing when the flag carries none.
    """
    blocks = BROKEN_DEPRECATED if variant == BROKEN else DEPRECATED
    block = blocks.get((command, flag))
    since = DEPRECATED.get((command, flag), {}).get("deprecated_since", "")
    # The release before carries only the deprecations it had made.
    if block is None or (
        variant == PREVIOUS and release_key(since) > release_key(version)
    ):
        return {}
    return {"lifecycle": block}


def warn_deprecated(command: str, words: list[str], broken: bool) -> None:
    """Warn about each deprecated flag a call uses.

    Args:
        command: The command.
        words: The call's words.
        broken: Whether to warn on stdout.
    """
    for flag in words[1:]:
        block = DEPRECATED.get((command, flag))
        if block is None:
            continue
        print(
            f"warning: `{NAME} {command} {flag}` is deprecated since "
            f"{block['deprecated_since']} and is removed in {block['removed_in']}; "
            f"use `{NAME} {block['replacement']}` instead.",
            file=sys.stdout if broken else sys.stderr,
        )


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
    gone = {name: {"lifecycle": removed_block(name)} for name in REMOVED}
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
                **gone.get(c.name, {}),
                "mutating": ("yes" if c.mutating else "no") if broken else c.mutating,
                "destructive": "no" if broken else c.destructive,
                "flags": [
                    {"name": option, **lifecycle(c.name, option, variant, version)}
                    for option in c.options
                ],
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
            json_mode,
            REMOVED[words[0]],
            f"{words[0]} was removed in 2.0",
            broken,
            REPLACED[words[0]],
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
    warn_deprecated(chosen.name, words, broken)
    if chosen.name == "check-update":
        emit(check_update(broken))
        return 0
    if chosen.name == "changelog":
        answer = changelog(
            words, PREVIOUS_VERSION if variant == PREVIOUS else VERSION, broken
        )
        if answer is None:
            return fail(json_mode, "VALIDATION", "--since needs a version", broken)
        emit(answer)
        return 0
    emit({"schema_version": WIRE_VERSION, "ok": True, "command": chosen.name})
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
