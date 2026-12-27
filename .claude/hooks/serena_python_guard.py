"""PreToolUse hook: change existing Python files through Serena, not Edit or sed.

Blocks Edit/Write and the common in-place shell edits on a .py file that already
exists in the project. New files, other file types, files outside the project and
agent worktrees (whose Serena may serve the main checkout) are allowed.

Does nothing until `make serena-setup` has shown that Serena works here and written
.serena/enabled. Deleting that file turns the guard off.
"""

import json
import os
import re
import shlex
import sys
from pathlib import Path

REASON = (
    "{file} is existing Python code: change it through Serena (serena-refactor skill). "
    "Use s.edit.replace_content for a few lines, s.edit.replace_symbol_body for a whole "
    "function, s.edit.insert_after_symbol to add one, s.lsp.rename_symbol to rename. "
    "If Serena is down, tell the user; only they turn this off (delete .serena/enabled)."
)
#: A here-document: its body is text being written, so it is left out.
HEREDOC = re.compile(r"<<-?\s*(['\"]?)(\w+)\1(.*?)\n.*?^\s*\2\s*$", flags=re.S | re.M)
SEPARATORS = {";", "&&", "||", "|", "&", "(", ")", "\n"}


def edited_by_shell(command: str) -> list[str]:
    """The .py paths a shell command edits in place or writes over."""
    command = HEREDOC.sub(r"\3", command)
    lexer = shlex.shlex(
        command.replace("\n", " ; "), posix=True, punctuation_chars=True
    )
    lexer.whitespace_split = True
    try:
        tokens = list(lexer)
    except ValueError:
        return []
    found, segment = [], []
    for token in [*tokens, ";"]:
        if token not in SEPARATORS:
            segment.append(token)
            continue
        names = [Path(word).name for word in segment]
        python = [word for word in segment if word.endswith(".py")]
        for at, word in enumerate(segment[:-1]):
            if word in {">", ">>", ">|"} and segment[at + 1].endswith(".py"):
                found.append(segment[at + 1])
        in_place = any(re.match(r"-[a-zA-Z]*i|--in-place", word) for word in segment)
        if in_place and {"sed", "gsed", "perl"} & set(names):
            found += python
        if "tee" in names:
            found += python
        segment = []
    return found


def main() -> None:
    """Read the hook's payload and deny the call when it edits existing Python."""
    call = json.load(sys.stdin)
    root = Path(os.environ.get("CLAUDE_PROJECT_DIR") or call["cwd"]).resolve()
    if not (root / ".serena" / "enabled").exists():
        return
    given = call.get("tool_input") or {}
    if call.get("tool_name") == "Bash":
        paths = edited_by_shell(given.get("command", ""))
    else:
        paths = [given.get("file_path", "")]
    for path in paths:
        full = (Path(call.get("cwd") or root) / path).resolve()
        if full.suffix != ".py" or not full.is_file() or not full.is_relative_to(root):
            continue
        inside = full.relative_to(root)
        if inside.parts[:2] == (".claude", "worktrees") or inside.parts[0] == ".venv":
            continue
        decision = {
            "hookEventName": "PreToolUse",
            "permissionDecision": "deny",
            "permissionDecisionReason": REASON.format(file=inside),
        }
        print(json.dumps({"hookSpecificOutput": decision}))
        return


if __name__ == "__main__":
    main()
