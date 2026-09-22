# miri — Claude Code plugin

Reads MIRI metadata out of the wheels you already have installed, and
speaks up when a dependency change is one the package's own author
flagged.

## Install

```bash
claude plugin marketplace add miri-whl/miri-py
claude plugin install miri@miri
```

From a local clone, point at the checkout instead:

```bash
claude plugin marketplace add /path/to/miri-py
claude plugin install miri@miri
```

The plugin needs `miri` on PATH or in the project's virtualenv
(`pip install miri-py`). Without it every binding stays silent — that is
the designed behaviour, not a failure, so the plugin is safe to install
globally and leave on in projects that have never heard of MIRI.

## What it adds

**An MCP server** (`miri-context`) exposing the metadata of installed
MIRI-ready packages: the API surface, usage patterns, lifecycle and
migration guides. Agents read the author's own description of a package
instead of inferring one from source.

**A skill** (`miri-wheels`) that tells an agent when and how to reach for
that metadata.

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

## State

Per project, under `.generated/`: `dependency-snapshot.json` (the
manifest as last committed), `install-snapshot.json` (installed versions
and content digests) and `binding-ledger.json` (findings already
delivered, so they are not repeated). Deleting any of them re-seeds it
silently on the next run.
