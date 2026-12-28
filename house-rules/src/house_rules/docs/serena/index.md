# Set up Serena

[Serena](https://oraios.github.io/serena/) lets Claude Code find, edit and rename Python by symbol, so it knows which
class an attribute belongs to and which calls are real. house-rules sets it up the same way in every repo and proves
that it works.

The proof matters because Serena can fail without saying so. When its analyser runs outside the repo's `.venv`, it
can't resolve installed packages, and it leaves callers out of its answers with no error.

## Once per repo

1. Install house-rules with the `serena` extra, `house-rules[serena]`, in the repo's `.venv`.
2. Write the shared files:

    ```bash
    house-rules serena init
    ```

3. Name a call that you know of in `house-rules.toml`. Choose a method that one other file calls, across a package
   border if the repo has one:

    ```toml
    [serena]
    method = "Report/render"
    file = "src/app/report.py"
    caller = "src/app/cli.py"
    ```

4. Commit the files. Everyone who clones the repo then has them.

`init` writes four files and keeps what is already there:

| File | What it holds |
|---|---|
| `.serena/project.yml` | Serena's settings for the repo, with the fix that makes its analyser use `.venv` |
| `.serena/.gitignore` | Keeps each person's own Serena files out of git. To share Serena's memories, write `!/memories` in it |
| `.claude/settings.json` | The two hooks below, added after any the repo has. The file is written back with an indent of 2 |
| `.claude/skills/serena-refactor/SKILL.md` | The skill that tells Claude when and how to use Serena |

Put notes about your repo in the `initial_prompt` of `.serena/project.yml`, such as the files that name Python code as
text. After an upgrade of house-rules, `house-rules serena init --update` replaces the skill with the new one.

## Once per person

```bash
uv tool install -p 3.13 serena-agent
serena init
claude mcp add --scope user serena -- serena start-mcp-server --context claude-code --project-from-cwd
```

## Once per checkout

```bash
house-rules serena setup
```

It adds the checkout to the projects Serena trusts, because Serena ignores the analyser fix in one it doesn't trust.
It then starts a fresh Serena and asks for the call you named. When the answer is right, it writes `.serena/enabled`,
which turns the hooks on.

Restart Serena afterwards, because one that is already running keeps its old settings and a new chat may reuse it. In
VS Code or Cursor, run `Developer: Reload Window`. In a terminal, quit Claude Code and start it again.

If you resume an old chat after that, it can have the hooks on and no Serena tools, and then it can't edit Python. This
has happened once in Cursor. A new chat may bring the tools back. If it doesn't, delete `.serena/enabled` to turn the
hooks off until Serena is back.

`house-rules serena check` asks the same question and changes nothing. It can find the caller before you run `setup`,
and it then tells you that the checkout isn't trusted yet.

## The hooks

| Hook | What it does |
|---|---|
| `serena guard` | Blocks `Edit`, `Write` and shell edits such as `sed -i` on a Python file that already exists, and names the Serena call to use |
| `serena remind` | Passes reads and searches of Python on to Serena's own reminder, which speaks up at the third in a row |

Serena's reminder counts every `cat` and `awk` as reading code, whatever the file is. `serena remind` leaves out the
calls that touch only logs, settings and other text.

Both do nothing in a checkout without `.serena/enabled`, so nobody needs Serena to work on the repo. Delete that file
to turn them off. New files, and the worktrees that agents use under `.claude/worktrees`, are never blocked.

To check each Serena edit against the house rules as well, add `mcp__serena__serena_repl` to the matcher of
`house-rules hook edit`. See [Claude Code hooks](../claude-code-hooks.md).

## Read next

- [Serena's limits](limits.md)
- [The refactoring cycle](../refactor/cycle.md)
