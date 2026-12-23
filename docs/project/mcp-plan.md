<img src="../assets/miri-red.png" alt="miri" width="120">

# miri, install to clean-up: the MCP plan

**Status: built and released in v0.12.0 (tag on `7c802a8`). The page keeps the plan as it was written;
the work after it is the [shared layout](shared-layout.md).** It walks the miri lifecycle as `main` stood at
`6bd9031` on 2026-12-15. For each stage it says what the CLI does today, what a producer MCP
server would add, and the slice that would add it. Each section has a figure, and those figures
also print in the [PDF](mcp-plan.pdf) of this page.

This page is the companion to the [MCP readiness audit](mcp-readiness-audit.md), which measured
the code against the arghos MCP blueprint and found what stands in the way (findings F1 to F8).
Those findings are cited here by number. The same work, cut into tracks and tasks, is the
phase 0.12.0 plan in the memory bank.

## Contents

- [The short answer](#the-short-answer)
- [Terms](#terms)
- [1. The lifecycle at a glance](#1-the-lifecycle-at-a-glance)
- [2. Where everything lives](#2-where-everything-lives)
- [3. How the server picks a project](#3-how-the-server-picks-a-project)
- [4. The shape after the work](#4-the-shape-after-the-work)
- [5. A fix over MCP, call by call](#5-a-fix-over-mcp-call-by-call)
- [6. How a confirm token is checked](#6-how-a-confirm-token-is-checked)
- [7. One background run](#7-one-background-run)
- [8. Every stage: CLI and MCP](#8-every-stage-cli-and-mcp)
- [9. What is missing, and what to build](#9-what-is-missing-and-what-to-build)
- [10. The slices in order](#10-the-slices-in-order)
- [11. Kept off MCP on purpose](#11-kept-off-mcp-on-purpose)
- [12. Decisions for you](#12-decisions-for-you)

## The short answer

- The CLI covers the producer loop from `init` to `score`. It has no answer for cleaning up,
  and reading a result means opening the file `score -o` wrote.
- miri already has the outer parts. Every command answers `--json` in one envelope with a closed
  set of error codes, and the consumer side has its own MCP server and a Claude Code plugin.
- The producer side lacks the one path. The work sits in Click functions that print and exit
  (audit [F1 and F2](mcp-readiness-audit.md#findings-gravest-first)), so a server has nothing it
  can call.
- The producer server would be a second server, `miri serve`, beside the consumer's `miri mcp`.
  The two answer different questions: one works on the project you are building, the other
  reads the packages you have installed.
- The work comes in four slices. Slice 0 records the contract and deprecates the dead surfaces.
  Slice 1 builds the service layer and serves the read-only tools. Slice 2 adds the tools that
  write or run code, each behind a confirm token. Slice 3 teaches the agent.

## Terms

| Term | Meaning |
|---|---|
| Project | The folder holding one package's `pyproject.toml`, its source, its `.venv` and its `dist/` |
| Front end | A way in: the CLI or an MCP server. None of them decides anything |
| Service layer | `service/`, planned: one function per command that every front end calls |
| Producer server | `miri serve`, planned: the producer commands served as MCP tools for one project |
| Consumer server | `miri mcp`, today: eight read-only tools over the packages installed beside miri |
| Tool | One operation an agent can call, such as `score` or `generate`, with typed arguments and a typed answer |
| Envelope | The answer's wrapper: `schema_version`, `ok`, then the payload or an error with a code |
| Plan | What a gated operation would touch: the files it would write, or the code it would run. A plan tool returns it with a token |
| Confirm token | A one-use token a plan tool returns; the matching tool refuses to start without it |
| Background run | A long operation that answers with an id at once; the agent follows it with `run_status` |
| Resource | A file served at an address such as `miri://project/...`, so an agent needs no path |
| Slice | One step of this plan that leaves the suite green and ships on its own |

## 1. The lifecycle at a glance

The lifecycle has nineteen stages in five phases. Each card carries two pills:

- The first pill says what miri does today. Green does it, amber does it partly or by hand, and
  grey does not apply.
- The second pill names the slice that brings the stage to the producer server. The consumer
  stages already have their server, so their pill is green.

![Nineteen stage cards in five phases, each with its two pills](mcp-readiness/lifecycle.svg)

*Figure 1. Two of those stages, 10 and 11, have amber borders because they run the project's
own code: `build` runs the build backend, and `score --execute` runs the wheel's examples. Each
amber pill marks a gap, and every gap is listed in
[section 9](#9-what-is-missing-and-what-to-build) with its fix.*

## 2. Where everything lives

miri spans three places: the machine, the project and the wheel. The machine holds what is
installed once, such as Chrome, the analysis tools and the plugin. Below the machine, the project
holds miri itself, in its own virtualenv, along with everything miri writes. The wheel, built from that project,
carries the metadata out to the people who install it.

![The three places, with what each holds](mcp-readiness/where-things-live.svg)

*Figure 2. Of those places, the project matters most to a server. Its virtualenv holds miri
because miri reports on the packages installed beside it, and the plugin's launcher refuses a
miri from anywhere else (`plugins/miri/bin/miri_mcp.py:128`). Likewise, a client entry for the
producer server would name one project, as the CLI's path arguments do.*

## 3. How the server picks a project

The CLI takes a path on every command. The producer server, unlike the CLI, would pick its
project once, when the client starts it, and serve that folder until it stops.

![The server tries -C PATH, then CLAUDE_PROJECT_DIR, then a pyproject.toml in the current folder, and the first match wins](mcp-readiness/project-pick.svg)

*Figure 3. That order is a proposal. Its second step is the rule the consumer launcher already
follows (`plugins/miri/bin/miri_mcp.py:146-147`), and with it both servers would agree on the
project inside Claude Code. Keeping that step is [decision 3](#12-decisions-for-you).*

## 4. The shape after the work

Today each command's Click function holds its own work. After Slice 1, that work moves into
`service/`, and the CLI and the producer server both call it. Each service function follows the
five rules that the audit sets out under [The one path](mcp-readiness-audit.md#the-one-path)
before its findings.

![The service layer under both front ends, with its one consent gate and the consumer server beside it](mcp-readiness/one-path.svg)

*Figure 4. Its dashed boxes are planned. The solid consumer server stays as it is and keeps
calling `miri_framework` directly.*

## 5. A fix over MCP, call by call

An agent calls `score` on the wheel, reads the report's first move, and fixes what it names.
That `score` call is free and answers at once. The fixes are not free: each tool that writes
files or runs code needs a plan, a token and the person's yes. One of those tools, `build`, also
answers with a run id, because a build outlasts the call.

![That session call by call: score, plan_generate, the person's yes, generate, build in the background, run_status, and a fresh score](mcp-readiness/session.svg)

*Figure 5. Each step in it starts from the report's `first_move`, a field the report already
carries (`cli/commands/score_render.py:185`). That field is miri's own advice, which the agent
follows instead of inventing a fix. On the CLI the same session is `miri score`, `miri generate`,
`miri build`, then `miri score` on the new wheel.*

## 6. How a confirm token is checked

Two kinds of operation need a person's yes. The first kind writes into the project: `init`,
`generate` and `validate --fix-auto`. The second kind runs the project's own code: `build` and
`score --execute`. Each refusal happens before anything is written or run.

![The checks a gated operation passes, in order: another gated run, the signature and age, the arguments and plan, and reuse](mcp-readiness/token-check.svg)

*Figure 6. These checks, taken from arghos's `server/confirm.py`, make the token the MCP side
of the CLI's `--yes`. The first of them, the
busy check, runs before the token is read, and a retry therefore keeps its token. Its answer,
`BUSY`, would be a new code: today only `UPDATE_CHECK_UNAVAILABLE` is retryable
(`miri-framework/src/miri_framework/cli/output.py:96`).*

## 7. One background run

A build or an executing score can take minutes, longer than a client waits. Such a run starts
on its own task in the server, which answers with the run's id. The agent then asks
`run_status` until the run ends.

![The run's states: it starts, then ends done, failed or cancelled; a second gated run is refused as busy](mcp-readiness/background-run.svg)

*Figure 7. Only one of these runs goes at a time, because two builds into one `dist/` would
race. A failed run ends with the same `ServiceError` and code that the CLI turns into an exit
status.*

## 8. Every stage: CLI and MCP

"By hand" means a step outside miri, such as opening a file or deleting a folder.

### Setting up: stages 1 to 7

| Stage | CLI | MCP, planned | Today / MCP |
|---|---|---|---|
| **1 Tools and Chrome** | Chrome prints `score --format pdf`; flake8, mypy, bandit and others are found on `PATH`; `miri doctor` lists what it found | n/a: the machine's own installs | yes / n/a |
| **2 Add the plugin** | `claude plugin install miri@miri` brings the consumer server, the `miri-wheels` skill and three hooks | The producer server joins the plugin's `.mcp.json` | n/a / S3 |
| **3 Teach the agent** | The `miri-wheels` skill covers the CLI and the consumer side | A producer MCP skill, held to the tool table by a test | part / S3 |
| **4 Install in the venv** | The release wheel and its `SHA256SUMS`, or a clone and `make setup`; miri is not on PyPI | n/a: the server runs from this install | yes / n/a |
| **5 Check the setup** | `miri doctor`, `miri version` | `doctor`, `version` | yes / S1 |
| **6 Connect a client** | None: `miri mcp` serves the consumer side only | `miri serve -C PATH`; `--print-config` prints the `claude mcp add` line | n/a / S1 |
| **7 Scaffold** | `miri init PATH`; `--dry-run` shows the plan | `plan_init`, then `init` with the token | yes / S2 |

### The producer loop: stages 8 to 14

| Stage | CLI | MCP, planned | Today / MCP |
|---|---|---|---|
| **8 Write metadata** | `miri generate PATH` writes `agent-metadata/` and `_miri.py` | `plan_generate`, then `generate` | yes / S2 |
| **9 Validate** | `miri validate PATH`; `--fix-auto` writes with no plan to show first | `validate` in S1; `plan_validate_fix` and `validate_fix` in S2 | yes / S1, S2 |
| **10 Build the wheel** | `miri build` runs the backend and writes `dist/`; `--attest` rewrites the wheel | `plan_build`, then `build`, in the background | yes / S2 |
| **11 Score** | `miri score WHEEL`; `--execute --yes` runs the examples | `score` in S1; `plan_score_execute` and `score_execute` in S2 | yes / S1, S2 |
| **12 Analyze the source** | `miri analyze-code PATH` runs the outside tools | `analyze_code` | yes / S1 |
| **13 Gate a release** | `score --fail-on`, `--fail-under`, `--previous-release`, `--compare-to` | The same arguments on `score` | yes / S1 |
| **14 Read the results** | `score -o` writes JSON, HTML or PDF, read by hand | The last report served as a resource | by hand / S2 |

`check`, `changelog` and `conformance` sit beside these stages and become read-only tools in
S1. `upgrade-metadata` is a stub that answers `NOT_IMPLEMENTED`
([audit F4](mcp-readiness-audit.md#f4-two-advertised-surfaces-do-nothing)) and becomes no tool.

### The consumer side and winding down: stages 15 to 19

| Stage | CLI | MCP | Today / MCP |
|---|---|---|---|
| **15 Read a dependency** | `miri consume PACKAGE` | `miri mcp`, eight tools, today | yes / yes |
| **16 Flag risky edits** | The plugin's hooks call `miri trigger` after edits and installs | n/a: hooks, not tools | yes / n/a |
| **17 Stay current** | `miri check-update`; the plugin can lag, and its marketplace entry still says 0.7.2 (audit F5) | `check_update` | part / S1 |
| **18 Clean up** | By hand: delete old wheels in `dist/` and old report files | None | by hand / n/a |
| **19 Uninstall** | `pip uninstall miri-py`, `claude plugin uninstall miri`; Chrome and the tools stay | n/a | yes / n/a |

## 9. What is missing, and what to build

Each gap names its slice and the audit finding behind it. For each gap, the fix changes the
CLI and the server together and keeps the two equal.

### G1 · No recorded contract (Slice 0, F8)

**Today.** The machine-output tests check each answer's shape and none of its values.

**Build.** One test records every read command's `--json` on a fixed fixture project and wheel.
Those recordings then prove each later slice.

### G2 · Wrong or dead surfaces (Slice 0, F3 to F5)

**Today.** `--describe` marks neither `build` nor `init --force` as destructive. It also
advertises two surfaces that do nothing: `doctor --fix` and `upgrade-metadata`. The plugin's
marketplace entry advertises a stale version as well, 0.7.2.

**Build.** `--describe` marks `build` and `init --force` for what they do. Both dead surfaces
are deprecated in 0.12.0 and removed in 0.14.0, because each shipped in a release and
MIRI-CLI-037 forbids removing a released surface without a deprecation first. The plugin
version test reads the marketplace entry too.

### G3 · No one path (Slice 1, F1 and F2)

**Today.** The work lives in Click functions, and failures end the process through `emit_error`
and `sys.exit`.

**Build.** One function per command in `service/`, behind a layer test. Each function raises a
`ServiceError` carrying an `ErrorCode` and reports progress to a `ProgressSink`. Those errors
become exit codes in one place in the CLI, and the recordings from G1 still match.

### G4 · Output a server cannot share (Slice 1, F6 and F7)

**Today.** Eleven `print` calls in domain code write to stdout, where a server speaking over
stdio sends its replies. Each stray line would corrupt that stream, and the progress bars live in
the CLI as well.

**Build.** Those prints go to stderr or into the result, and progress goes through the sink.

### G5 · No producer server (Slices 1 and 2)

**Build.** `miri serve`, with the MCP SDK as an optional extra that one module imports. That
module serves a table naming every tool and the command it mirrors.

- Slice 1, read-only: `check`, `validate`, `score`, `analyze_code`, `changelog`, `version`,
  `doctor`, `conformance`, `check_update`.
- Slice 2, gated: `plan_init`, `init`, `plan_generate`, `generate`, `plan_validate_fix`,
  `validate_fix`, `plan_build`, `build`, `plan_score_execute`, `score_execute`, `run_status`,
  `cancel_run`.

### G6 · No consent beyond `--yes` (Slice 2)

**Today.** Only `score --execute` asks first or takes `--yes`; `validate --fix-auto` writes
without showing a plan.

**Build.** A plan function for every gated operation, the confirm token, and three new codes:
`CONFIRMATION_REQUIRED`, `RESOURCE_NOT_FOUND` and a retryable `BUSY`.

### G7 · Paths that leave the project (Slice 2)

**Build.** The server refuses any path outside the project folder, through a symbolic link too.

### G8 · An agent that only knows the CLI (Slice 3)

**Build.** A producer MCP skill and the plugin's second server, both generated from the tool
table. Each has a test that fails when it drifts from the code.

### G9 · Nothing cleans up (later, if [decision 8](#12-decisions-for-you) says so)

**Build.** `miri clean --keep N` for old wheels and reports, behind a plan and a token on MCP.

## 10. The slices in order

The four slices run in order, each building on the one before.

![The four slices: Slice 0, the contract; Slice 1, one path; Slice 2, gated tools; Slice 3, teach the agent](mcp-readiness/slices.svg)

*Figure 8. Each slice leaves `make qa-quick` and `make test` green, and ships on its own. HTTP
comes after Slice 3.*

| Slice | Phase 0.12.0 tasks | Done when |
|---|---|---|
| 0 | S0, and the audit's F3 to F5 | Every read command's `--json` matches its recording; `--describe` marks `build` and `init --force`; both dead surfaces are deprecated |
| 1 | S1, S2, S4, M1 to M3, and F6 and F7 | The recordings still match; the layer test fails on a bad import; each read tool equals its command's `--json` |
| 2 | S3, M4 to M7 | Each refusal in figure 6 has a test; a build outlives its call; a path outside the project is refused |
| 3 | K1 to K3, D1 to D3 | Freshness tests hold the skill and the plugin to the tool table; a hand check from Claude Code works |

## 11. Kept off MCP on purpose

- The consumer commands, `consume`, `mcp` and `trigger`. `miri mcp` already serves that side.
- `upgrade-metadata` and `doctor --fix`, which have nothing behind them to call.
- Installing miri, the plugin or the analysis tools. The server needs them installed to start.
- Uploading a wheel. miri builds and scores; publishing stays with the person.
- HTTP, until an agent that cannot start a process needs it.

## 12. Decisions for you

1. **Slice 0 first?** Recommended: yes. Every later slice proves itself against its recordings.
2. **What is the command called?** Recommended: `miri serve -C PATH`. Reusing `miri mcp` would
   give one command two unrelated servers.
3. **Does the server read `CLAUDE_PROJECT_DIR`?** Recommended: yes, as the consumer launcher
   does.
4. **Is `score --network` gated?** Recommended: no. Mark the tool `open_world`, and keep the
   network off unless the call asks for it.
5. **Does `build` count as running the project's code?** Recommended: yes. The backend runs the
   project's own build hooks, so `build` is gated and runs in the background.
6. **A new retryable `BUSY` code?** Recommended: yes. A refused second run must not read as a
   permanent failure.
7. **HTTP now or later?** Recommended: later.
8. **A `clean` command for old wheels and reports?** Recommended: not yet.
