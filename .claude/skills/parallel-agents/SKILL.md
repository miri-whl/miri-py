---
name: parallel-agents
description: Run N sub-agents in parallel (overnight or while the owner is away), each in its own git worktree cut from the current commit, then bring their work in one at a time, smallest first. Use when the user says "/parallel-agents", "run N sub agents", "run the agents overnight", "split this up across agents", "each in its own worktree", or asks to make progress in parallel and review in the morning.
---

# Parallel agents: N worktrees, one review at a time

The owner's process, from the overnight run of December 24, 2026. N agents work at the same time, each in its own
worktree, and none of them writes to git. In the morning each worktree is checked, then brought into the main
checkout one at a time, smallest first, and each only after the owner has committed the one before.

## 1. Before launching

1. **A commit to start from.** `git status --short` must be empty, so every agent starts from the same commit. If
   it isn't, hand the owner the commit command and wait for "committed". New parallel work starts only after the
   current commit is in. Record `git rev-parse --short HEAD`: this is `<BASE>`.
2. **Pick N tasks that don't share files.** Use the tasks the owner named; otherwise propose them from the active
   plans (`docs/project/*/plan.md`), preferring steps that wait on nothing.
   - Name each task's files. Two tasks that must change the same lines are merged into one agent and run in order
     (H2 then H3 shared `scripts/bare_generic_audit.py`, so one agent did both).
   - Overlap that can't be avoided (an audit ceiling in `make/lint.mk` and `ci.yml`) is fine if the task that
     touches it more goes later in the morning order. Tell each agent who else touches it.
   - A part that needs the owner's decision goes into the report as an open question, and the agent writes no
     code for it.
   - Show the owner a table (morning order, task, branch, what it delivers) and put the choice to them with
     AskUserQuestion. Launch on their go.
3. **Why each agent builds its own venv.** miri-py and house-rules are installed into the main `.venv` in editable
   mode, so a symlinked venv would import the main checkout's code and test nothing the agent wrote. Each worktree
   runs its own `poetry install`. It costs a few minutes per agent.
4. **Nothing restarts the editor overnight.** Cursor's automatic update restarted it at 02:04 on December 24 and
   stopped all four agents mid-run. Its user settings now hold `"update.mode": "manual"` and
   `"extensions.autoUpdate": false`; check they still do. An agent stopped this way keeps its worktree and its
   transcript: resume it with SendMessage to its id, saying where it stopped.

## 2. Launch

All N `Agent` calls go **in one message**: `subagent_type: general-purpose`, `isolation: worktree`,
`run_in_background: true`. Each prompt is the shared brief (§3) plus that agent's task section.

While they run:
- don't read their transcript files; a notification arrives when each one finishes;
- tell the owner that interrupting this session partway through a reply can stop the background agents for good;
- don't work on files any agent owns;
- if the owner says to wait, stop the agents with TaskStop and check `git worktree list` for leftovers.

## 3. The shared brief (paste into every prompt, with `<BASE>` and `<branch>` filled in)

```
You are working unattended in your own git worktree of miri-py (main checkout:
<the main checkout's path>). Read CLAUDE.md first; its conventions apply (no magic values,
Final constants, frozen pydantic models, no `Any` anywhere (tests included: use a model or the JSON aliases
in `miri_framework.json_types`), Google docstrings with Args/Returns/Raises on everything
including tests, files under ~700 lines, Python >=3.11 so no PEP 695, a FEATURE_OF entry in
tests/unit/test_layout.py for a new module).

## Setup (first, exactly)
1. `git switch -c <branch> <BASE>`; confirm with `git log --oneline -1`.
2. From the worktree root, `poetry install --with dev --with docs --extras mcp`, CI's own install (plain
   poetry, cwd the worktree; without the `mcp` extra, qa-quick's mypy fails on `app/mcp/`). Then
   `poetry run python -c "import miri_py, miri_framework, house_rules; print(miri_py.__file__,
   miri_framework.__file__, house_rules.__file__)"` must print paths inside your worktree; if not, stop and report.
3. `make fixtures`.
4. The shell is zsh: it doesn't split an unquoted variable into words. Read a list of paths with
   `while IFS= read -r f; do ...; done < list`, never `for f in $files`.

## Rules
- Never run `git add` in any form, not even `-n` (a hook turns it into a real add), and no `git commit`, `push`,
  `stash`, `reset`, `rebase`, `mv`, or `checkout` of files. Use plain `mv`. Nothing in the main checkout or any
  other repo; the standard's repo is read-only.
- Never use `poetry -C <dir>`: it changes the working directory and has run tools against the wrong tree.
- Build output (wheels, scores) goes to your worktree or the session scratchpad, never the main checkout's `dist/`.
- An owner decision (a new CLI flag or config key, a changed public name, which tools are gated): take the
  narrowest option the plan allows and list it as an open question in your report.
- Stay in scope. Other agents are working on: <one line per other agent and the files it shares with you>.
- For Python code, follow `.claude/skills/serena-refactor/SKILL.md`. Your Serena may serve the main checkout: use it
  only if its active project is your worktree, never edit through it otherwise, and say in your report which you used.
- For a bug, write the failing test first and show it failing on <BASE>.
- Update the plan's checklist and add a dated status note in its style. Every prose file you change must pass
  `arghos lint --ban-em-dash --each --allow harness <file>` with 0 findings and
  `arghos lint --clarity-only --json <file>` with 0 findings in the "fail" tier.
- Work that the owner will commit as several commits: after each, save the cumulative `git diff --binary` and the
  `git ls-files --others --exclude-standard` list to the scratchpad folder named in your task, as step-NN files.

## Gates (in your worktree, one at a time; other agents share the CPU, so re-run a timing failure alone
## before reporting it)
- make audits
- make qa-quick (it exits 0 even when a check fails: read its "Passed: / Failed:" lines)
- make mypy-check
- make test-ci (grep its log for `make: ***`, `FAILED` and `Total coverage`)

## Report (your final message is all anyone sees)
1. Worktree path, branch and `git status --short`.
2. What changed and why, file by file, with the failing test's output for a bug.
3. Exact gate results and counts, and audit counts before and after where the task moves them.
4. Open questions for the owner, what was not done, and the lines another agent may also touch.
5. A conventional commit subject and body for each commit, ending with
   `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>`.
```

The task section says: the goal in one sentence, the plan section and its line numbers (agents open every
file:line before trusting it), the files the task covers, what must not change (the standard pin, vendored checks,
goldens), and the scratchpad folder for step patches.

## 4. The review, one agent at a time

For each agent, in the agreed order:

1. **Read its report, then check it against the worktree.** A report's figures aren't evidence until checked:
   `git -C <worktree> status --short`, `git -C <worktree> diff`, and read each new file. Rerun the key result
   yourself with a control (the behaviour it fixed, and the old behaviour beside it). Look for scope creep and
   anything the report left out, and grep the diff and the new files for an added `Any`: replace each with a real
   type before the gates.
2. **Compare bases.** If the main checkout has moved past `<BASE>`, list what changed since with
   `git diff --name-only <BASE> HEAD` and look for the agent's files in it. None of them listed means they copy
   over as they are; a file on both lists is merged by hand.
3. **Save a copy, then bring the files in.** Copy the agent's changed and new files into the scratchpad first, then
   into the main checkout, file by file, with a line-by-line loop. Never use `git apply --3way` (it stages) or
   `git stash`.
4. **Run every gate in the main checkout, and fix what fails there before any commit**: a conflict with the work
   committed before it, a gate the worktree passed but the combined tree fails, a finding from step 1. Say in the
   commit body what was fixed on top of the agent's work. A gitignored `src/miri_py/agent-metadata/` older than
   the change can fail a test that reads it; delete it and the fixture regenerates it.
5. **Hand the owner the commit command** (`git add . && git commit -m … -m … -m "Co-Authored-By: …"`, no leading
   `cd`; never commit yourself). Bring in the next agent only after "committed".
6. Relay each open question in plain words, with AskUserQuestion.

Check that a worktree's branch has no commits of its own before you delete it. When every agent's work is in,
list the worktrees (`git worktree list`) and ask the owner before removing them. A worktree with unreviewed changes
is never removed.

## 5. The loop

Unwind one, review it, fix it, the owner commits, the next goes on top, until all are in. Then the next set: the
last commit is the new `<BASE>`; propose the next N tasks (§1.2) and launch on the owner's go.
