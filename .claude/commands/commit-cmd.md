# /commit-cmd — give me a commit command to run myself

**Output a single runnable `git` command + message. DO NOT run it.**

The user runs the command themselves. Your job is only to produce it.

## Hard rules

- **DO NOT execute** the commit. No `git commit`, no `git add`, no `git push`
  via tools. Just print the command as a copy-pasteable block.
- **Always start with `git add .`** to stage the whole working tree. Do **NOT**
  stage files individually by name. Do **NOT** propose a path-scoped commit.
- One command only, of the form `git add . && git commit -m … -m …`.
- No `--amend`, no `--no-verify`, no `git push`.

## What to do

1. Look at what's changed (read-only): `git status -s` and
   `git --no-pager diff --stat HEAD` so the message is accurate.
2. Write a **Conventional Commits** message:
   - Subject: `type(scope): summary` (feat / fix / refactor / docs / chore / test).
   - Body (`-m`): what changed and why (root cause), any temporary workarounds
     and when they'll be properly fixed.
   - Trailer (`-m`): `Co-Authored-By: Claude Fable 5 <noreply@anthropic.com>`
   - If the user passed `$ARGUMENTS`, use it as the subject/intent.
3. Print exactly one fenced ```bash block with the full command — clean, nothing
   trailing, ready to paste and run. Then stop.

## Output shape

```bash
git add . && git commit -m "type(scope): summary" -m "Body: what changed, why, any workaround." -m "Co-Authored-By: Claude Fable 5 <noreply@anthropic.com>"
```

Then stop. The user will run it.
