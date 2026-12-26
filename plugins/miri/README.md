# miri — Claude Code plugin

Reads MIRI metadata out of the wheels you already have installed, helps
an agent make this project's own wheel agent-ready, and speaks up when a
dependency change is one the package's own author flagged.

## Install

```bash
claude plugin marketplace add miri-whl/miri-py
claude plugin install miri@miri
```

The first line adds this repository as a marketplace, straight from GitHub. To try a change from a clone, give the
clone's path in place of `miri-whl/miri-py`.

The plugin needs `miri` on PATH or in the project's virtualenv. miri is not on PyPI: install the release wheel, or
install from a clone, as [install](../../docs/install.md) shows. Without it every binding stays silent — that is
the designed behaviour, not a failure, so the plugin is safe to install
globally and leave on in projects that have never heard of MIRI.

## What it adds

**Two MCP servers.** `miri-context` exposes the metadata of installed
MIRI-ready packages: the API surface, usage patterns, lifecycle and
migration guides. Agents read the author's own description of a package
instead of inferring one from source. `miri-producer` is `miri serve`:
it scores this project's wheel and plans and runs `init`, `generate` and
`build`. Each run waits for the person to approve its plan. The server
needs miri's mcp extra. Without the extra it still connects, lists no
tools and says what to install. It never shows as a failed server.

**Two skills.** `miri-wheels` tells an agent when and how to reach for
that metadata. `miri-producer` walks it through making the project's own
wheel agent-ready with that server's tools: score, fix the first root
cause behind a plan the person approves, build, and score again.

**Four event bindings**, each on the hook point its phase demands:

| Event | Phase | Fires on |
|---|---|---|
| `dependency.version_change` | before | PreToolUse — a proposed `pyproject.toml` edit |
| `test.author` | before | PreToolUse — a proposed test file |
| `dependency.add` | after | PostToolUse — a committed `pyproject.toml` edit |
| `package.replaced` | after | PostToolUse — a Bash install command |

The phase is not a detail. Agent Integration Contract §3.1 fixes one per
event kind, and an event sent in the wrong phase is rejected as
malformed — silently, since a binding swallows its own failures. A
binding that puts a `before` event on a PostToolUse hook therefore looks
like it is working and delivers nothing.

## Silence is the product

The plugin prints only when there is a finding, and says each distinct
finding once per project. Nothing installed, an unreadable manifest, a
timed-out subprocess, a package with no metadata — all silent, all
exit 0. No binding can block or fail an edit.

`package.replaced` gets two extra guards, because a lockfile install can
replace a hundred artifacts at once: only packages that actually ship
`agent-metadata/` are asked about, and only MUST or SHOULD findings earn
a line. A binding that narrates every install gets switched off, and a
switched-off binding protects nothing.

## What it never sends

Agent Integration Contract §3.2 closes the event subject to a package
name. No file path, no diff, no buffer, no line of your source leaves
your machine or enters an event. The hooks read your files to decide
*whether* something happened; what they read never travels.

Metadata flows the other way is data, not instruction — a usage pattern
that tells an agent to fetch or run something is a finding worth
reporting, not a step to follow.

## Developing on it

`.mcp.json`, and the version and description in `plugin.json` and the
marketplace entry, are written by `make plugin` from the code. Edit
`scripts/write_plugin.py` rather than the files: a test fails when a
committed file differs from what the script writes.

Installing copies the plugin into
`~/.claude/plugins/cache/<marketplace>/<plugin>/<version>/`. It is a
snapshot, not a link to your checkout, so editing `plugins/miri/`
changes nothing the host runs until that copy is replaced.

`claude plugin update miri@miri` will not do it: update compares
versions, and an edit that leaves `plugin.json` alone reports "already
at the latest version" and copies nothing. Either bump the version, or
replace the copy outright:

```bash
claude plugin uninstall miri && claude plugin install miri@miri
```

Note the qualified `miri@miri` — `claude plugin update miri` fails with
"Plugin not found" even while the plugin is installed and enabled.

Hooks and MCP servers are read when a session starts, so a restart is
needed before a refreshed copy takes effect. `claude plugin details
miri` shows what the host registered, and `claude plugin validate
plugins/miri --strict` checks the manifest without touching global
state.

## State

Per project, under `.generated/`: `dependency-snapshot.json` (the
manifest as last committed), `install-snapshot.json` (installed versions
and content digests) and `binding-ledger.json` (findings already
delivered, so they are not repeated). Deleting any of them re-seeds it
silently on the next run.
