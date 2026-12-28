# Claude Code hooks

house-rules has two Claude Code hooks. The edit hook checks each file Claude Code edits, as soon as the edit lands.
The Stop hook runs the whole check, and any extra commands, when Claude Code ends a turn.

Add both to `.claude/settings.json` (in a Poetry project, prefix each command with `poetry run`):

```json
{
  "hooks": {
    "PostToolUse": [
      {
        "matcher": "Edit|Write|MultiEdit",
        "hooks": [{ "type": "command", "command": "house-rules hook edit" }]
      }
    ],
    "Stop": [
      {
        "hooks": [{ "type": "command", "command": "house-rules hook stop" }]
      }
    ]
  }
}
```

## `house-rules hook edit`

Reads the hook's JSON on stdin and scans the edited file twice: as it is now, and as HEAD has it. For each rule
whose count in that file rose, it exits 2 and prints the new findings:

```
src/miri_py/core/version_manager.py: no-isinstance-dict has 3 findings in this file, 2 at HEAD.
  line 573: isinstance on dict; read the document through a model instead
Fix what this edit added, or mark a deliberate site with `# ast-grep-ignore: <rule id>`.
```

Claude Code shows that to the model, which fixes the edit. Findings the file already had at HEAD don't block, and the
hook tells them from new ones as `check --base` does ([Commands](commands.md)). A file
outside `paths`, or one matching `exclude`, passes without a scan. Any other file is scanned, and each rule's
`language` decides what it can match.

An edit can lower a count by adding a bare `# ast-grep-ignore`, one that names no rule, because that comment hides
every rule on its line. The hook therefore also counts those comments, and blocks when the file has more of them
than HEAD's copy, with the message `check` gives:

```
src/app.py:1: `# ast-grep-ignore` names no rule, so it hides every rule on its line. Name one: `# ast-grep-ignore: <id>`.
```

Some tools edit files through code and name none, such as Serena's `mcp__serena__serena_repl`. Add the tool's name to
the hook's `matcher`. The hook then judges every file that differs from HEAD and was written in the last 60 seconds,
and leaves older changes to the Stop hook.

The edit hook stays silent in a repo with no commit yet, because it has no HEAD to compare with. The Stop hook and
`check` in CI still judge every file.

## `house-rules hook stop`

When Claude Code ends a turn, and a file under `paths` differs from HEAD (new untracked files included), it runs
`check` and then each command in `stop-also`:

```toml
[hooks]
stop-also = ["poetry run mypy src"]
```

In a repo with no commit yet, every file under `paths` counts as changed.

If anything fails, it exits 2 and Claude Code continues the turn to fix it. For a rule over its ceiling, it lists
only the findings HEAD's copy of their file lacks, as `check --base HEAD` does, so the model sees what the turn added
and not every old finding. In a repo with no commit yet, it lists them all. `house-rules check --all` lists every
finding that counts. If the next stop fails again, it reports
the failure and lets the turn end, so a failure the model can't fix doesn't hold the session forever. A `stop-also`
command that can't start is skipped.

## When a hook can't judge

Both hooks exit 0 on anything they can't judge: input that isn't the hook's JSON, a settings file that doesn't read,
git unable to say what changed. The edit hook also exits 0 in a repo with no commit yet. A hook that blocked on its
own errors would stop work for no reason. `house-rules check` in CI is the gate that doesn't give way.
