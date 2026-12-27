"""Set Serena up for this checkout, and prove that it finds callers.

Serena runs its Python analyser outside the project's `.venv` unless
`.serena/project.yml` says otherwise, and it reads that part of the file only from
a trusted project. Without it, Serena misses callers and reports no error. So
`setup` trusts this checkout, asks a fresh Serena who calls a method whose caller
is known, and writes `.serena/enabled` only when the answer is right. The Claude
Code hooks in `.claude/settings.json` do nothing until that file exists.

    make serena-setup    trust this checkout, check, turn the hooks on
    make serena-check    check only
"""

import argparse
import asyncio
import os
import re
import shutil
import sys
from pathlib import Path
from typing import Final

import yaml
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client
from mcp.types import CallToolResult, TextContent

ROOT: Final[Path] = Path(__file__).resolve().parents[2]
ENABLED: Final[Path] = ROOT / ".serena" / "enabled"
#: Serena's own settings, for every project of one person.
SERENA_CONFIG: Final[Path] = (
    Path(os.environ.get("SERENA_HOME") or Path.home() / ".serena") / "serena_config.yml"
)
TRUST_KEY: Final[str] = "trusted_project_path_patterns"
TRUST_LINE: Final[re.Pattern[str]] = re.compile(
    rf"^{TRUST_KEY}:[ \t]*(\[\])?[ \t]*$", flags=re.MULTILINE
)
TRUST_ALL: Final[str] = "**"
#: Where `uv tool install` puts commands; an editor's PATH often leaves it out.
USER_BIN: Final[Path] = Path.home() / ".local" / "bin"
SERVER_ARGS: Final[tuple[str, ...]] = (
    "start-mcp-server",
    "--context",
    "claude-code",
    "--project-from-cwd",
)
#: A method, and the one source file that calls it. Serena misses the caller when
#: its analyser can't resolve `miri_framework`.
KNOWN_METHOD: Final[str] = "LintReport/timed"
KNOWN_METHOD_FILE: Final[str] = (
    "miri-framework/src/miri_framework/reporting/lint_report.py"
)
KNOWN_CALLER: Final[str] = "src/miri_py/features/score/service/score.py"
QUESTION: Final[str] = (
    "sorted({r.symbol.relative_path for r in s.lsp.find_referencing_symbols("
    f"{KNOWN_METHOD!r}, {KNOWN_METHOD_FILE!r}).references}})"
)
SESSION_ID: Final[re.Pattern[str]] = re.compile(r"session id is `(\w+)`")
ANSWER_TIMEOUT_SECONDS: Final[float] = 90.0
INSTALL_SERENA: Final[str] = "uv tool install -p 3.13 serena-agent"
REGISTER_SERENA: Final[str] = (
    "claude mcp add --scope user serena -- serena " + " ".join(SERVER_ARGS)
)


class SetupError(Exception):
    """A step that can't go on, worded for the person running it."""


def find_command(name: str) -> str:
    """A command's path, looked for on PATH and in uv's folder.

    Args:
        name: The command, such as `serena`.

    Returns:
        Its path, or "" when it isn't installed.
    """
    return shutil.which(name, path=f"{USER_BIN}{os.pathsep}{os.environ['PATH']}") or ""


def with_trust(config: str, root: Path) -> str:
    """Serena's own settings, with one more trusted project.

    The file is edited as text because its comments document each setting.

    Args:
        config: The text of `serena_config.yml`.
        root: The checkout to trust.

    Returns:
        The new text, or the same text when the checkout is already trusted.

    Raises:
        SetupError: The setting isn't written as a block list.
    """
    trusted = (yaml.safe_load(config) or {}).get(TRUST_KEY) or []
    if str(root) in trusted or TRUST_ALL in trusted:
        return config
    entry = f'{TRUST_KEY}:\n- "{root}"'
    if TRUST_KEY not in config:
        return f"{config.rstrip()}\n\n{entry}\n"
    changed, count = TRUST_LINE.subn(lambda _: entry, config)
    if count != 1 or str(root) not in yaml.safe_load(changed)[TRUST_KEY]:
        raise SetupError(f'Add "{root}" to {TRUST_KEY} in {SERENA_CONFIG} yourself.')
    return changed


def text_of(result: CallToolResult) -> str:
    """The text a tool answered with.

    Args:
        result: The tool's result.

    Returns:
        Its text blocks, joined.
    """
    return "\n".join(b.text for b in result.content if isinstance(b, TextContent))


async def callers_found(serena: str) -> str:
    """Ask a fresh Serena which files call the known method.

    Args:
        serena: The path of the `serena` command.

    Returns:
        Serena's answer as text, or its manual when that names no session.
    """
    server = StdioServerParameters(
        command=serena,
        args=[*SERVER_ARGS, "--open-web-dashboard", "false"],
        cwd=ROOT,
        env=dict(os.environ),
    )
    with Path(os.devnull).open("w") as quiet:
        async with (
            stdio_client(server, errlog=quiet) as (read, write),
            ClientSession(
                read, write, read_timeout_seconds=ANSWER_TIMEOUT_SECONDS
            ) as session,
        ):
            await session.initialize()
            manual = text_of(await session.call_tool("initial_instructions", {}))
            found = SESSION_ID.search(manual)
            if found is None:
                return manual
            question = {"session": found.group(1), "code": QUESTION}
            return text_of(await session.call_tool("serena_repl", question))


def check() -> None:
    """Prove that Serena finds the known caller.

    Raises:
        SetupError: Something is missing, or Serena missed the caller.
    """
    serena = find_command("serena")
    if not serena:
        raise SetupError(f"Serena isn't installed. Run: {INSTALL_SERENA}")
    if not find_command("uvx"):
        raise SetupError("uvx isn't installed: https://docs.astral.sh/uv/")
    if not (ROOT / ".venv").is_dir():
        raise SetupError("This checkout has no .venv. Run: make setup")
    print(f"Asking Serena what calls {KNOWN_METHOD} (up to a minute)...")
    try:
        answer = asyncio.run(callers_found(serena))
    except* Exception as failed:
        raise SetupError(f"Serena didn't answer: {failed.exceptions}") from failed
    if KNOWN_CALLER not in answer:
        raise SetupError(
            f"Serena missed the caller in {KNOWN_CALLER}. It answered: {answer}\n"
            "Is this checkout trusted? Run: make serena-setup"
        )
    print(f"Serena found the caller in {KNOWN_CALLER}.")


def setup() -> None:
    """Trust this checkout, check Serena, and turn the hooks on.

    Raises:
        SetupError: A step can't go on.
    """
    if not find_command("serena"):
        raise SetupError(f"Serena isn't installed. Run: {INSTALL_SERENA}")
    if not SERENA_CONFIG.is_file():
        raise SetupError(f"{SERENA_CONFIG} is missing. Run: serena init")
    before = SERENA_CONFIG.read_text(encoding="utf-8")
    after = with_trust(before, ROOT)
    if after != before:
        SERENA_CONFIG.write_text(after, encoding="utf-8")
        print(f"Added {ROOT} to the trusted projects in {SERENA_CONFIG}.")
    ENABLED.unlink(missing_ok=True)
    check()
    ENABLED.write_text("Written by make serena-setup. Delete to turn the hooks off.\n")
    print("The Claude Code hooks are on. Delete .serena/enabled to turn them off.")
    print(f"If /mcp in Claude Code doesn't list serena, run: {REGISTER_SERENA}")
    print(
        "A Serena that is already running keeps its old settings, and a new chat may "
        "reuse it. In VS Code or Cursor, run `Developer: Reload Window`; in a "
        "terminal, quit Claude Code and start it again."
    )


def main() -> int:
    """Run one of the two commands.

    Returns:
        0 when it succeeded, else 1.
    """
    parser = argparse.ArgumentParser(description="Set up or check Serena here.")
    parser.add_argument("command", choices=("setup", "check"))
    command = parser.parse_args().command
    try:
        setup() if command == "setup" else check()
    except SetupError as problem:
        print(problem, file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
