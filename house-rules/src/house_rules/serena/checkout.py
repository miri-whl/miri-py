"""Preparing one checkout: trust it, prove Serena works, turn the hooks on."""

from __future__ import annotations

import asyncio
import fnmatch
import os
import re
import shutil
from collections.abc import Callable
from pathlib import Path
from typing import Final

import yaml

from house_rules.config import KnownCall, Settings
from house_rules.constants import CONFIG_FILE, TEXT_ENCODING, ConfigKey
from house_rules.jsonio import Node, ToolError
from house_rules.serena.client import SERVER_ARGS, running
from house_rules.serena.guard import ENABLED_FILE

TRUST_KEY: Final[str] = "trusted_project_path_patterns"
_TRUST_LINE: Final[re.Pattern[str]] = re.compile(
    rf"^{TRUST_KEY}:[ \t]*(\[\])?[ \t]*$", flags=re.MULTILINE
)
SERENA: Final[str] = "serena"
#: Where `uv tool install` puts commands; an editor's PATH often leaves it out.
_USER_BIN: Final[Path] = Path.home() / ".local" / "bin"
VENV_DIR: Final[str] = ".venv"
INSTALL_SERENA: Final[str] = "uv tool install -p 3.13 serena-agent"
REGISTER_SERENA: Final[str] = (
    "claude mcp add --scope user serena -- serena " + " ".join(SERVER_ARGS)
)
#: Reports one step to the person running the command.
Say = Callable[[str], None]


def serena_config() -> Path:
    """Serena's own settings, for every project of one person.

    Returns:
        The file's path, whether it exists or not.
    """
    home = os.environ.get("SERENA_HOME")
    folder = Path(home) if home else Path.home() / ".serena"
    return folder / "serena_config.yml"


def find_command(name: str) -> str:
    """A command's path, looked for in uv's folder and on PATH.

    Args:
        name: The command, such as `serena`.

    Returns:
        Its path, or "" when it isn't installed.
    """
    search = os.pathsep.join([str(_USER_BIN), os.environ.get("PATH", "")])
    return shutil.which(name, path=search) or ""


def with_trust(config: str, root: Path) -> str:
    """Serena's own settings, with one more trusted project.

    The file is edited as text because its comments document each setting.

    Args:
        config: The text of `serena_config.yml`.
        root: The checkout to trust.

    Returns:
        The new text, or the same text when the checkout is already trusted.

    Raises:
        ToolError: The setting isn't written as a block list.
    """
    if is_trusted(config, root):
        return config
    entry = f'{TRUST_KEY}:\n- "{root}"'
    if TRUST_KEY not in config:
        return f"{config.rstrip()}\n\n{entry}\n"
    changed, count = _TRUST_LINE.subn(lambda _: entry, config)
    if count != 1 or not is_trusted(changed, root):
        raise ToolError(f'Add "{root}" to {TRUST_KEY} in {serena_config()} yourself.')
    return changed


def is_trusted(config: str, root: Path) -> bool:
    """Whether Serena's settings trust a checkout.

    Args:
        config: The text of `serena_config.yml`.
        root: The checkout.

    Returns:
        True when a pattern, such as `/work/**`, matches its path or names it.
    """
    path = str(root)
    return any(
        path == one or fnmatch.fnmatchcase(path, one) for one in _trusted(config)
    )


def _trusted(config: str) -> tuple[str, ...]:
    """The projects a settings file trusts.

    Args:
        config: The file's text.

    Returns:
        Their patterns.
    """
    patterns = Node(yaml.safe_load(config)).at(TRUST_KEY).each()
    return tuple(pattern.text() for pattern in patterns)


def check(settings: Settings, say: Say) -> None:
    """Prove that Serena finds the caller this repo names.

    Args:
        settings: The repo's settings.
        say: Reports each step.

    Raises:
        ToolError: Something is missing, or Serena missed the caller.
    """
    known = settings.known_call
    if known is None:
        raise ToolError(
            f"{CONFIG_FILE} has no [{ConfigKey.SERENA}] table. Name a method, its "
            "file, and another file that calls it, so the check has an answer to "
            "expect."
        )
    serena = find_command(SERENA)
    if not serena:
        raise ToolError(f"Serena isn't installed. Run: {INSTALL_SERENA}")
    if not find_command("uvx"):
        raise ToolError("uvx isn't installed: https://docs.astral.sh/uv/")
    if not (settings.root / VENV_DIR).is_dir():
        raise ToolError(f"This checkout has no {VENV_DIR}. Install the project first.")
    say(f"Asking Serena what calls {known.method} (up to a minute)...")
    answer = asyncio.run(_callers(serena, settings.root, known))
    if known.caller not in answer:
        raise ToolError(
            f"Serena missed the caller in {known.caller}. It answered: {answer}\n"
            "Is this checkout trusted? Run: house-rules serena setup"
        )
    say(f"Serena found the caller in {known.caller}.")
    config = serena_config()
    text = config.read_text(encoding=TEXT_ENCODING) if config.is_file() else ""
    if not is_trusted(text, settings.root):
        say(
            f"But {config} doesn't list this checkout as trusted, so Serena may ignore "
            "the settings in .serena/project.yml. Run: house-rules serena setup"
        )


async def _callers(serena: str, root: Path, known: KnownCall) -> str:
    """Ask a fresh Serena which files call the known method.

    Args:
        serena: The `serena` command's path.
        root: The checkout.
        known: The method to ask about.

    Returns:
        Serena's answer.
    """
    async with running(serena, root) as session:
        return await session.run(
            "sorted({r.symbol.relative_path for r in s.lsp.find_referencing_symbols("
            f"{known.method!r}, {known.file!r}).references}})"
        )


def setup(settings: Settings, say: Say) -> None:
    """Trust this checkout, check Serena, and turn the hooks on.

    Args:
        settings: The repo's settings.
        say: Reports each step.

    Raises:
        ToolError: A step can't go on. The hooks are then off.
    """
    enabled = settings.root / ENABLED_FILE
    if not find_command(SERENA):
        raise ToolError(f"Serena isn't installed. Run: {INSTALL_SERENA}")
    config = serena_config()
    if not config.is_file():
        raise ToolError(f"{config} is missing. Run: serena init")
    if not enabled.parent.is_dir():
        raise ToolError(
            "This repo has no Serena settings. Run: house-rules serena init"
        )
    before = config.read_text(encoding=TEXT_ENCODING)
    after = with_trust(before, settings.root)
    if after != before:
        config.write_text(after, encoding=TEXT_ENCODING)
        say(f"Added {settings.root} to the trusted projects in {config}.")
    enabled.unlink(missing_ok=True)
    check(settings, say)
    enabled.write_text(
        "Written by house-rules serena setup. Delete it to turn the hooks off.\n",
        encoding=TEXT_ENCODING,
    )
    say(f"The Claude Code hooks are on. Delete {ENABLED_FILE} to turn them off.")
    say(f"If /mcp in Claude Code doesn't list serena, run: {REGISTER_SERENA}")
    say(
        "A Serena that is already running keeps its old settings, and a new chat may "
        "reuse it. In VS Code or Cursor, run `Developer: Reload Window`; in a "
        "terminal, quit Claude Code and start it again. If a resumed chat then has no "
        "Serena tools, try a new chat."
    )
