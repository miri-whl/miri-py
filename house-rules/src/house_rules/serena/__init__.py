"""Serena, set up the same way in every repo.

Serena finds, edits and renames Python by symbol. It misses callers without an
error when its analyser runs outside the repo's `.venv`, so the setup here proves
that it finds a known caller before anything depends on it.

- `shared` writes the files a repo commits: Serena's settings, the Claude Code
  hooks and the skill.
- `checkout` prepares one checkout: it trusts the folder, checks Serena and turns
  the hooks on.
- `client` asks a fresh Serena a question.
- `guard` and `shell` hold the two hooks.
- `cli` is the command line.
"""
