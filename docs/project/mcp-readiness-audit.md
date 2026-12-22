<img src="../assets/miri-red.png" alt="miri" width="120">

# MCP readiness audit: one path for the CLI and an MCP server

**Status: audit complete, no code changed.** It ran on 2026-12-15 against `main` at
`6bd9031` (miri-py 0.11.2 plus the 0.11.3 fixes). It measures miri-py against the arghos
MCP blueprint (`arghos/docs/design/mcp-blueprint.md`, release 0.10.0 of arghos), which describes
how a project with a CLI adds an MCP server that gives an agent the same operations.
The plan that follows from it is phase 0.12.0 in the memory bank.

Contents:

- [Summary](#summary)
- [The one path](#the-one-path)
- [Findings, gravest first](#findings-gravest-first)
- [Already in place](#already-in-place)
- [The blueprint's checklist, measured](#the-blueprints-checklist-measured)
- [Decisions and open questions](#decisions-and-open-questions)
- [How it was run](#how-it-was-run)
- [What this audit does not establish](#what-this-audit-does-not-establish)

## Summary

miri-py has the outer parts of an MCP-ready CLI and is missing the middle. Every command
already answers `--json` in the envelope the blueprint uses, and its errors come from a
closed set of codes. `miri --describe` already marks which commands write and which run package code.
Every command that writes already has a `--dry-run`, and three of them build a plan before
acting.

The missing piece is the single path both front ends would call. The work each command
does lives in the CLI layer, in Click functions and in helper modules beside them, and
those functions end the process with `sys.exit` when they fail. A server cannot call
functions that exit. Until each operation moves behind a service function that returns a
value and raises a typed error, a server would have to shell out to `miri` and parse its
output. The blueprint's first rule forbids that arrangement.

The audit also found five smaller defects that matter for a server: tool annotations
derived from `--describe` would mark `build` and
`init --force` safer than they are; `doctor --fix` and `upgrade-metadata` do nothing; the plugin marketplace entry is stuck
at 0.7.2; eleven domain-code `print` calls write to stdout; and no test records what each
command's `--json` says.

## The one path

The rule is that the CLI and the MCP server are two front ends on one service layer, and
neither decides anything. A front end parses its input, calls one service function and
presents the answer. The project's own standards already say this for handlers in
general (`separation-of-concerns.mdc`, "Separation Layers": handlers do request and
response, services do the logic). The CLI does not follow
that rule yet; the figure shows the layers it would follow.

![Both front ends call the service layer and pass its one consent gate; the consumer server calls miri_framework directly](mcp-readiness/one-path.svg)

A service function in this design follows five rules:

1. It takes typed arguments, a Pydantic request model or plain typed parameters, and
   never a Click context.
2. It returns the payload model the command already emits under `--json`
   (`GeneratePayload`, `LintReport`, `ValidationPayload` and the rest), so the CLI's
   machine output is unchanged.
3. It raises a `ServiceError` carrying an `ErrorCode` from the existing closed set. The
   CLI turns that error into an exit code and the server turns it into an error result;
   the service function itself prints no envelope and calls no `sys.exit`.
4. It reports progress to a `ProgressSink`. The CLI draws the sink as today's Rich
   progress bars, and the server records it for a `run_status` tool.
5. It never prompts. An operation that writes or runs code takes a consent value. The
   CLI builds that value from `--yes` or a prompt, and the server builds it from a
   verified confirm token. Both pass through the same gate inside the service layer.

The operations belong in `miri_py/service/`, one module per command family. Their shared pieces (`ServiceError`, `ProgressSink` and the envelope builders) belong in
`miri_framework`, because the envelope and `ErrorCode` already live there
(`miri_framework/cli/output.py`). A layer check enforces the direction: `cli` and
`server` may not import each other, and `service` imports neither. No module in
`core`, `linter`, `builders`, `parsers`, `consume` or `mcp` imports the CLI today, and the
check would pass on its first run.

## Findings, gravest first

### F1. No one path: the operations live in the CLI layer

Each command's Click function is the entry point, and the work sits in it or in a module
beside it in `cli/`. The table gives the entry function's length, measured with an AST
pass, and where the operation's own logic lives.

| Command | Entry function | Where the operation's logic lives | Plan before acting |
|---|---|---|---|
| `build` | 246 lines | `cli/build.py` (647 lines): `_run_build_command` runs the backend in a subprocess; `_generate_metadata`; `cli/build_steps.py` attests wheels | yes, `_plan_build` behind `--dry-run` |
| `score` | 159 lines | `cli/commands/score_cmd.py` (699 lines): release-gate policy in `_apply_gates`, previous-release resolution in `_earlier_report`, execute consent in `_require_execute_consent` | not needed; `--execute` asks for consent |
| `generate` | 120 lines | two CLI layers: `generate_cmd.py` wraps `cli/generate.py`'s `generate_command` | yes, a `PlannedDocument` list |
| `doctor` | 97 lines | `cli/commands/doctor_cmd/probes.py` (521 lines) | not needed |
| `analyze-code` | 91 lines | `cli/commands/code_quality.py` (529 lines) runs the external tools | not needed |
| `init` | 88 lines | `cli/init.py` (517 lines): `plan_init`, `_update_pyproject_toml`, `_write_scaffold` | yes, `plan_init` |
| `validate` | 72 lines | `cli/validate.py` (559 lines): `--fix-auto`'s writers (`_apply_auto_fixes`, `MissingFileFix`) | **no** |
| `check`, `check-update`, `version`, `consume`, `changelog`, `trigger`, `mcp`, `conformance` | 27 to 92 lines | mostly delegate already | not needed |
| `upgrade-metadata` | stub | nothing: it answers `NOT_IMPLEMENTED` (see [F4](#f4-two-advertised-surfaces-do-nothing)) | n/a |

An MCP tool for `init` or `validate --fix-auto` would therefore have nothing to call
except the Click command. Three commands already have the piece a confirm token needs, because each builds its
plan before acting.

### F2. An error ends the process

`emit_error` in `miri_framework/cli/output.py:402` builds the failure envelope, prints it
and calls `sys.exit` at line 447. It has 25 call sites in `src/miri_py`, and the CLI has
36 exit points in total. A server that called a command's code would be killed by the
first failure. The success path already separates the two steps: `build_success_envelope` builds the
document, and `emit_success` prints it. The failure
path needs the same split. The service layer raises, and only the CLI exits.

### F3. `--describe` understates what some commands do

The blueprint derives each tool's annotations from the command manifest. A writing tool
then cannot be advertised to an agent as read-only. For miri they would come from `miri --describe`, whose `destructive` and `mutating` fields are live today. Measured against what the code
does, the manifest is right about `score --execute`, `validate --fix-auto`, `generate` and
`init` without `--force`, and wrong or silent in these places:

| Command or flag | `--describe` says | What the code does |
|---|---|---|
| `build` | mutating, not destructive | runs the project's build backend, which is the project's own code, and `--attest` rewrites a wheel in place (`core/wheel_enhancer.py:406`) |
| `init --force` | not marked | overwrites existing files |
| `--output` on `score`, `analyze-code` and `validate`; `mcp --log` | not marked | each writes a file |
| `score --network`, `check-update` | no field exists | each contacts an external endpoint |

The first two would let a server advertise a tool as safer than it is. The last row
needs a field the `cli-describe-v1` schema does not have, which would be a proposal to
the standard; until then the server would set the MCP `open_world` hint from its own
table.

### F4. Two advertised surfaces do nothing

`doctor` offers `--fix` ("Attempt to fix common issues automatically"), stores it at
`cli/commands/doctor_cmd/__init__.py:94`, and never reads it again. Its only other use is
the message suggesting the user run with `--fix`. A `doctor` tool with a `fix` argument would offer an agent an action that does not
exist.

`upgrade-metadata` is the second. `--describe` lists it as mutating, with `--backup`,
`--dry-run` and `--target-version`, and its code answers `NOT_IMPLEMENTED` with a
non-zero exit whatever it is given (`cli/commands/upgrade_cmd.py:65`). Its docstring
says it keeps its name only until it is implemented or retired, and `miri generate`
already rewrites every metadata document from source. Neither surface becomes a tool.
Both shipped in a release, and MIRI-CLI-037 forbids removing a released surface without a
deprecation first, so each is deprecated in 0.12.0 and removed in 0.13.0.

### F5. The marketplace entry is stuck at 0.7.2

`.claude-plugin/marketplace.json:20` lists the `miri` plugin at version `0.7.2`, while
`plugins/miri/.claude-plugin/plugin.json` says `0.11.2`. This is the defect reported as
miri-py #53, one file over. The test written for #53, `tests/unit/cli/test_plugin_version.py`, checks `plugin.json`
against the package version. It reads the marketplace only to
find the plugin's folder. Nothing checks the marketplace's own version field, which has
stayed at 0.7.2. That file would also carry the producer server's plugin entry.

### F6. Eleven domain-code prints write to stdout

Over MCP's stdio transport, stdout carries the protocol, and a stray line corrupts it. Most messages from domain code avoid that, because they already go to stderr. These
eleven do not:

- `core/schema_loader.py:406`, `413`, `416` and `445`
- `core/version_manager.py:556`
- `parsers/example_extractor.py:258`, `274` and `388`
- `parsers/example_patterns.py:233`, `257` and `355`

They are harmless under the CLI, where stdout is the terminal or the `--json` document
already has its own guard. Inside a stdio server, the same lines would interleave with responses.
Each should go to stderr or to the logger. The probe scripts under
`linter/checks/probes/` are correct as they are. They print JSON on purpose, because
they run in a child process whose stdout the parent reads.

### F7. Progress is drawn inside the commands

Progress bars are created in eight places, in six modules of the CLI layer (`build.py`,
`generate.py`, `init.py`, `validate.py`, `code_quality.py` and `doctor_cmd`). There is no
progress protocol for a server to record. This is what the blueprint's
`ProgressSink` replaces, and it matters most for `build` and `score --execute`, the two
operations long enough to need background runs.

### F8. Nothing records what `--json` says

`tests/unit/cli/test_machine_output.py` (17 tests) checks that every command emits one
JSON document with `schema_version` and the right envelope shape.
`tests/unit/cli/test_mutation_discipline.py` checks that every mutating command accepts
`--dry-run`. Neither records the content of each command's output, so moving a command's
logic behind a service function would have no test proving the output did not change.
That recording is the blueprint's first checklist step, and every later step relies on
it.

## Already in place

- Success is `{"schema_version", "ok": true, ...payload}` and failure is
  `{"ok": false, "error": {"code", "message", "retryable", "suggestions"}}`
  (MIRI-CLI-010, 013 and 014), which is the blueprint's envelope exactly.
- `ErrorCode` is a closed set of sixteen codes with `is_retryable()`, and codes are added
  but never repurposed. The plan adds `CONFIRMATION_REQUIRED` and `RESOURCE_NOT_FOUND`.
- `--describe` emits `destructive` and `mutating` on every command and flag
  (MIRI-CLI-040 and 041). F3 lists the corrections it needs.
- Every command that `--describe` marks as mutating accepts `--dry-run`, and a test
  enforces it.
- `score --execute --json` without `--yes` answers `EXECUTE_NOT_CONFIRMED` instead of
  printing a prompt into the JSON stream. arghos's hand check found that bug in arghos,
  and miri does not have it.
- `miri mcp` serves eight read-only tools over installed packages' metadata, and the
  `miri` plugin starts it and ships the `miri-wheels` skill. The producer server would
  sit beside it.
- `scripts/import_direction_audit.py` keeps `miri_framework` from importing `miri_py`,
  and no domain module imports the CLI.

## The blueprint's checklist, measured

| # | Step | State | Evidence |
|---|---|---|---|
| 1 | Record every command's `--json` | missing | F8 |
| 2 | Service layer with codes, envelope, progress | partial | codes and envelope exist; failures exit (F2); no progress protocol (F7) |
| 3 | Move each free command behind a service function | missing | F1 |
| 4 | Split writers into prepare, plan and run | partial | plans exist for `init`, `build` and `generate`; `validate --fix-auto` has none |
| 5 | Layer test | partial | framework direction enforced; CLI and service direction clean but unenforced |
| 6 | `mcp` extra and a stdio server | missing for the producer side | the consumer server is hand-rolled and separate |
| 7 | Every free command as a tool, with a contract test | missing | |
| 8 | Plan tools and confirm tokens | missing | the CLI's `--yes` covers `--execute` only |
| 9 | Background runs with status and cancel | missing | |
| 10 | Paths kept inside the workspace | missing | not needed by the CLI |
| 11 | Resources and prompts | missing for the producer side | |
| 12 | HTTP with a token and Host and Origin checks | missing | |
| 13 | Skills, plugin and client config | partial | plugin, skill and version test exist; F5 |
| 14 | Hand check from a real client | not started | |

## Decisions and open questions

Two decisions were taken on 2026-12-15, before this audit was written:

- There will be two servers. `miri mcp` stays the consumer context provider. The
  producer server is new and scoped to one project folder, because it writes into that
  project and can run its code.
- The producer server uses the official SDK as an optional extra. `pip install
  miri-py[mcp]` adds the `mcp` package, which one module imports. The core install does
  not change, and the consumer server keeps its own JSON-RPC.

Three questions are open:

1. **The producer server's command.** `miri serve -C PATH` keeps it apart from `miri mcp`;
   a flag on `miri mcp` would give one command two unrelated servers. The recommendation
   is `miri serve`.
2. **Whether `score --network` needs confirmation.** It sends the package's identity to
   advisory endpoints. The recommendation is no confirmation, an `open_world` hint, and
   the network off unless the call asks for it.
3. **Whether `build` counts as running code.** Its backend runs the project's own code. The recommendation is to treat it as running code: a plan tool, a confirm token
   and a background run, and a `destructive` mark in `--describe` (F3).

## How it was run

Every number above comes from the tree at `6bd9031`:

- `miri --describe` was read for each command's flags and safety fields, and each mark
  was compared with what the command's code does.
- An AST pass over `src/miri_py/cli` found every Click command and measured its entry
  function.
- `grep` counted `emit_error` call sites, `sys.exit` and `ctx.exit` sites, Rich progress
  sites, and `print` calls with no `file=sys.stderr` in `core`, `linter`, `builders` and
  `parsers`. Docstring examples were excluded, and each remaining hit was read.
- An import scan confirmed that no domain module imports the CLI.
- The plugin manifests and `tests/unit/cli/test_plugin_version.py` were read side by side.

## What this audit does not establish

- How long `build`, `analyze-code` and `score --execute` take on a real project. The
  background-run decision for `analyze-code` waits on that measurement.
- Whether each command's `--json` is deterministic between two runs. Recording the
  contract (step 1) will show which fields need normalising.
- Anything about the MCP SDK in this codebase. No server code was written.
- Whether F3's list is complete. It covers the flags whose behaviour was read; a
  behavioural test that watches the filesystem during each command would settle it.
