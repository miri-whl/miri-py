# Install

Three artifacts, and you probably do not want all of them. Which you need
depends on what you are trying to do.

| If you want to… | Install |
|---|---|
| Score a wheel, or make your own agent-ready | [miri-py](#miri-py) |
| Let an agent read installed packages' metadata while you work | [the Claude Code plugin](#the-claude-code-plugin) |
| Read the committee's check definitions directly, without miri-py | [miri-standard-checks](#miri-standard-checks) |

The first two are what most people want. `miri-standard-checks` installs
on its own as a dependency of miri-py — you only fetch it by hand if you
are building something else against the checklist.

## miri-py

**Not published yet.** There is no PyPI release and no GitHub release, so
`pip install miri-py` does not work. The repository is also private while
the tool is in incubation — unlike
[miri-standard](https://github.com/miri-whl/miri-standard), which is
public — so cloning needs access to the `miri-whl` organisation.

With access, install from source:

```bash
git clone https://github.com/miri-whl/miri-py.git
cd miri-py
make setup
```

Without it, the parts of MIRI that are public today are the standard
itself and the `miri-standard-checks` package below. Both are enough to
read the checklist and build against it; neither gives you the `miri`
command.

`make setup` creates the Poetry environment, installs dependencies —
including the pinned `miri-standard-checks` — and installs the git hooks.

Check it landed:

```bash
poetry run miri version    # miri 0.7.1
poetry run miri doctor     # 34 checks; System Status: HEALTHY
```

`miri doctor` is the one to run when something behaves oddly. It reports
the Python environment, which external analysis tools it can find, and
where the check definitions are being read from.

## miri-standard-checks

The committee's check definitions and JSON Schemas, as a data-only Python
package. miri-py reads every rule from this package at runtime — it keeps
no copy of its own, so what you score against is the released standard
rather than a mirror that can drift.

It is **not on PyPI**. It is served from the standard's own package index:

```bash
pip install \
  --index-url https://miri-whl.github.io/simple/ \
  miri-standard-checks
```

Poetry projects declare that index explicitly rather than globally, so a
typosquat on PyPI cannot answer for this name:

```toml
[[tool.poetry.source]]
name = "miri-whl"
url = "https://miri-whl.github.io/simple/"
priority = "explicit"

[tool.poetry.dependencies]
miri-standard-checks = { source = "miri-whl" }
```

The wheel is also attached to each [standard
release](https://github.com/miri-whl/miri-standard/releases), with
`SHA256SUMS` beside it.

### Why the version is pinned

miri-py pins an exact version — `miri-standard-checks (==0.7.1)` — not a
range. A definitions package is a supply-chain root: reweight one MUST to
zero and every wheel passes. A range would let that arrive silently.

Three things let you check what you got, without trusting the host:

```bash
python -c "import miri_standard_checks as c; print(c.manifest())"
```

- **The pin.** `manifest()` carries `checks_commit_sha` — the full
  40-character commit, never a tag, because a tag can be moved.
- **The content hash.** `content_digest()` covers the definition files
  themselves, so a repackage with the same version number does not match.
- **The file hash.** `sha256sum -c SHA256SUMS` beside the wheel. The build
  is reproducible, so two builds of one tag produce identical bytes.

miri-py checks the pin on every run and reports the checklist version and
commit in its output, so a mismatch is visible in the score rather than
buried.

## The Claude Code plugin

Ships inside the miri-py repository, which is also a Claude Code
marketplace. It installs from your clone:

```bash
claude plugin marketplace add /path/to/miri-py
claude plugin install miri@miri
```

Once the plugin reaches the default branch, `miri-whl/miri-py` works in
place of the path and clones from GitHub instead.

Confirm what the host registered:

```bash
claude plugin details miri
```

You should see one skill, two hook events and one MCP server. Restart
Claude Code afterwards — hooks and MCP servers are read when a session
starts.

### What it adds

**An MCP server** (`miri-context`) serving the metadata of installed
MIRI-ready packages: API surface, usage patterns, lifecycle and migration
guides. An agent reads the author's own description of a package instead
of inferring one from source.

**A skill** (`miri-wheels`) telling the agent when to reach for it.

**Four event bindings** that speak up when a dependency change is one the
package's author flagged — a deprecation, a breaking change, a successor
in a different namespace.

It needs `miri` on PATH or in the project's virtualenv. Without it every
binding stays silent, so it is safe to install globally and leave enabled
in projects that have never heard of MIRI.

### Removing it

```bash
claude plugin uninstall miri
claude plugin marketplace remove miri
```

That is the whole mechanism. The plugin installs nothing outside Claude
Code's own plugin directory, and removing it leaves no binding behind —
per-project state lives in `.generated/` in the projects themselves, and
deleting those files simply re-seeds them.

## What gets written where

| Path | What | Safe to delete |
|---|---|---|
| `~/.claude/plugins/cache/miri/` | the installed plugin copy | yes, reinstall restores it |
| `<project>/.generated/dependency-snapshot.json` | each manifest's dependencies as last seen | yes, re-seeds silently |
| `<project>/.generated/install-snapshot.json` | installed versions and content digests | yes, re-seeds silently |
| `<project>/.generated/binding-ledger.json` | findings already reported, so they are not repeated | yes, findings may repeat once |

Nothing is written outside the project and Claude Code's plugin
directory, and no artifact phones home.
