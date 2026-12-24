<img src="../assets/miri-red.png" alt="miri" width="120">

# miri's shared layout: the judge comes first

**Status, December 23, 2026: J0 is merged (#96). J1, J2, J3's core, J7, S1 and four of J4's parts are merged (#97), and C1 came with them. J4's lifecycle rules are built on `feat/shared-layout-j4-rules`. No other step has started. The owner decided D1 to D18 on December 20, 2026.** Measured on December 20, 2026, on `main` at
`7c802a8`, the commit tagged `v0.12.0`. Every claim about miri was checked against that commit with a
command. A [PDF](shared-layout.pdf) of this page has the same content and figures.

Three sister tools, arghos, wayfinder and miri, are adopting one shape: one Python package, a CLI for people
and an MCP server for agents, over one core. On December 20, 2026 the owner decided that the tools share no
code. Each tool keeps its own, and miri checks the shared contract in each tool's build. That decision makes
miri the judge of all three tools. A judge has to be right before it rules on anyone else.

This page is miri's part of that work. It covers what miri has today, what it must build, the owner's
decisions, and the steps in order. The work is tracked in miri-py issue #95, one issue per step.

**Sources.** The full audit is the plan in [`shared-layout/plan.md`](shared-layout/plan.md), with every
`file:line`, the decisions and the falsification log. Beside it, [`shared-layout/answers.md`](shared-layout/answers.md) answers the
other teams' questions. Both briefs live outside this repo: wayfinder's note to the teams, and arghos's note
to miri. The standard is arghos's `docs/design/layout-standard.md`, and the guide is "Tools for people and
agents", version 7.

## Contents

- [1. The short answer](#1-the-short-answer)
- [2. miri is deterministic](#2-miri-is-deterministic)
- [3. What miri can judge today](#3-what-miri-can-judge-today)
- [4. Error codes: the standard is right](#4-error-codes-the-standard-is-right)
- [5. Can anything write the judge?](#5-can-anything-write-the-judge)
- [6. The package layout](#6-the-package-layout)
- [7. Records](#7-records)
- [8. The decisions](#8-the-decisions)
- [9. The steps, in order](#9-the-steps-in-order)
- [10. miri's own score](#10-miris-own-score)

## 1. The short answer

1. miri uses no language model. It is deterministic: the same wheel always gets the same report.
2. miri can't judge the other two tools yet. Its wheel checks assume a library, its CLI checks run only on
   miri, and nothing checks an MCP server.
3. miri's error codes disagree with its own standard. The standard is right.
4. An agent can write into the judge, and one read-only tool runs the project's own code without asking.
   miri's tools let an agent place files in miri's rules folder, and its own file tools can rewrite
   anything.
5. miri's own wheel scores 98 read-only and 99 with `--execute`, with no MUST failure.
6. The plan is about 27.5 to 37.5 working days in 17 steps. The nine judge steps (J0 to J7, and S1) come
   first. They take 15 to 21 days, and arghos and wayfinder wait on them.

## 2. miri is deterministic

miri calls no language model, and no part of it is probabilistic. Its code imports no model SDK, and its
runtime dependencies include none. Its `pyproject.toml` says as much: "a linter ships no LLM SDKs". Two
model SDKs do sit in the dev group, used only by an untracked research folder that never ships. The plan's
first step, J0, removes them.

This was measured. miri scored the 0.12.0 wheel three times read-only and three times with `--execute`. Within
each mode, the three reports were byte-identical once the `generated_at` timestamp was removed.

Three inputs can still vary, and miri takes each one only when asked:

- `--network` fetches the URLs the judged package declares, and those servers can change their answers.
- `--execute` runs the wheel's own examples, which may not be deterministic.
- `build` runs the project's own build backend, and `analyze-code` runs packaging tools that execute it too.

The first depends on someone else's server. The others run code miri didn't write, and that code is what
the sandbox profile has to contain (section 5).

For the shared layout, this means part D's "a model writes; deterministic code judges" describes miri
already. miri is all judge. What part D asks of miri is to say so in its data: each command should declare
`uses_model: false`.

## 3. What miri can judge today

miri reads four families of checks from the standard. Figure 1 shows which of them can reach another tool.

![The three tools ship a wheel, a CLI and an MCP server. Of miri's four families, only the wheel checks run on all three; the CLI and discovery checks run only on miri, and nothing checks a producer MCP server](shared-layout/1-judge.svg)

*Figure 1. What each family can judge today, and after the plan.*

### The wheel checks assume a library

`miri score` runs the 43 `MIRI-PY` checks on any wheel. Those checks produced arghos's and wayfinder's score
of 19. Both tools fail the same 11 MUST checks, and one missing `agent-metadata/` folder explains ten of them.

Adding the folder isn't enough. A probe wheel built for this audit shows that a tool still fails five checks
that ask for an importable API: 007, 008 and 014, plus 015 and 036 under `--execute`.

The standard already has a way to set such checks aside. A check marked `conditional` leaves the score when
its condition doesn't apply. The fix is for the standard to let a wheel declare itself a tool, and to make
those five checks conditional on a library (decision D5).

### The CLI checks can't reach another program

The CLI family's subject is fixed to miri in `src/miri_py/miri.yaml:26`, and `miri conformance` takes no
target. Its 24 rules were written against miri's own CLI:

- 10 call commands only miri has, and one more expects the name `miri`.
- Five ask for more than their check does.

In a probe, these rules ran against the other two CLIs without editing anything. They passed 11 of the 24 for
arghos, and 1 for wayfinder.

Nineteen CLI checks have no rule at all, and fifteen of them are MUSTs. Those unchecked MUSTs leave the
family graded `undetermined` for every product, miri included.

Once the rules are fixed (decision D3), a product needs these to be checked:

- `--help` and `--version`.
- A `--describe` document that validates against the standard's schema.
- `--json` with the error envelope on every command.
- The `check-update` and `changelog --since` commands the standard names.
- A small standalone file for what `--describe` can't say, such as a removed command to call. It isn't a
  `pyproject.toml` table, because MIRI-CLI judges a CLI in any language.

### Nothing checks an MCP producer server

No family reads confirm tokens, background runs, tool annotations or output schemas. To fill that gap, arghos
has offered to draft the checks from its own server, and miri would write the rules that run them (decision
D4).

## 4. Error codes: the standard is right

The standard names five error codes. miri's list was written 73 minutes before the standard's table, and
nobody brought it into line afterwards.

| Meaning | The standard | miri today |
|---|---|---|
| Bad input | `VALIDATION` | `USAGE_ERROR`, `VALIDATION_ERROR`, `INVALID_PACKAGE_PATH` |
| Try again later | `TRANSIENT` | `BUSY`, `UPDATE_CHECK_UNAVAILABLE` |
| A flag or command was removed | `FLAG_REMOVED` | `SURFACE_REMOVED` |
| Needs the person's yes | `CONFIRMATION_REQUIRED` | `EXECUTE_NOT_CONFIRMED` |
| Credentials | `AUTH` | none |

miri does raise `CONFIRMATION_REQUIRED`, but only for a missing MCP confirm token. A missing `--yes` gets
`EXECUTE_NOT_CONFIRMED`. By comparison, arghos defines all five standard codes, and wayfinder defines four.

miri's rules accept only miri's codes. A rule like that passes miri and fails every other tool. miri even fails
its own check 013 as the check is worded. The check asks for `VALIDATION` when an argument is malformed, and
`miri --json changelog --since not-a-version` answers `ok: true` instead.

Both sides should change (decision D2):

1. The standard states that its five codes are a floor. A tool raises each one where it applies.
2. A tool may add documented codes of its own, such as wayfinder's `HARNESS_ERROR`. It never gives a standard
   name another meaning.
3. miri raises the standard's codes, and keeps its own only where none of the five fits.
4. miri promises never to rename a code. To keep that promise, each changed error also carries its old name in
   a `legacy_code` field for one minor release. The standard allows such fields.

## 5. Can anything write the judge?

miri has no model. The question for miri is whether an agent driving it can rewrite the judge: the rule files,
the scoring code, the wiring, or the checks package miri vendors. Figure 2 shows who can, and what would stop
them.

![Three writers reach the judge: an agent over MCP, an agent's own file tools, and code miri runs. Three planned guards stand on the other side: refusing writes into the judge, pinning the checks package, and a sandbox profile that mounts the judge read-only](shared-layout/2-trust.svg)

*Figure 2. What can write into the judge today, and the guards the plan adds.*

Over miri's MCP tools, an agent can't write content of its choosing. No tool takes file content, and no gated
tool writes a `.yaml`.

It can still make miri write miri's fixed outputs inside the judge. When an agent asks `generate` to write
into miri's rules folder, miri plans the write and hands over a confirm token. That write does no harm today only because the
rule loader reads `*.yaml`, and generate writes `.json` and `.md`. The same works for the vendored checks
package. There the damage is contained: a change breaks the package's digest, and miri refuses to score. The
digest is compared only with itself, though. An edit that also rewrites the package's manifest would pass.

The agent also approves its own runs. It calls the plan tool and receives the token itself. The token stops a
run that changed since the plan, but not a run nobody approved.

One tool runs the project's own code without any token. `analyze_code` is marked read-only and needs no
plan, yet the packaging tools it calls execute the project's `setup.py`. A test project whose `setup.py`
writes a marker file proved it: after `miri analyze-code`, the marker was there, and so was a `build/`
folder.

Outside miri's tools, nothing in miri stops an agent at all. Its own file tools can rewrite anything, and so
can the code that `build` and `score --execute` run.

The plan adds three guards (decision D10):

1. A gated tool refuses to write into installed packages, a `.venv`, or the judge's own folders.
   `analyze_code` becomes a gated tool, with a plan, like `build` (decision D18).
2. miri compares the checks package with a commit and digest it ships.
3. A sandbox profile mounts the judge read-only. Only there can the person's yes be enforced. Inside miri,
   the agent holds the token.

## 6. The package layout

miri's own layout audit moved every feature into `features/`, and put `app/` and `core/` beside them. Figure 3
shows what is left.

![On the left, miri_py today: app, core, nine features, the old linter, constants, schemas, templates and more at the root. On the right, after step L1: app, core with cli and mcp, data, features with models, engine, service, cli, mcp and report, plus the two MIRI files the standard should allow](shared-layout/3-layout.svg)

*Figure 3. The package today, and after step L1.*

Inside the features, the work is in the front ends. No feature has a `models.py` or a `report/` folder. Front
ends reach past their service in 50 import statements, across 22 of 30 front-end modules, and miri's own
layout test sees only one kind of those reaches.

The package's data sits in 11 places, and there is no `data/` folder.

A second package, `miri_framework`, holds much of what the standard calls `core/`: the error envelope, the CLI
kit and the reports. It ships in the same wheel, yet no layout rule looks at what it imports.

Some of this is the standard's to change (decision D13):

- Allow `_miri.py` at the package root, where `miri generate` writes it. Name `agent-metadata/` there too.
  miri's own MUST check requires the folder at that spot, and arghos's test passes it today only because it
  has no `__init__.py`.
- Let `__main__.py` import `app/`.
- Treat `miri_framework` as the outside half of `core/`, with a list of the names a front end may take from
  it.
- Let a feature's `models.py` re-export records that live in the framework, through aliases rather than
  copies.

The rest is miri's to move. That work waits for 0.14.0, which deletes the old `linter/` package and its
10,869 lines. Waiting for that deletion means no dead code gets moved.

## 7. Records

miri keeps no run, and the plan doesn't add one (decision D9). miri runs in CI and in editor hooks as a free,
deterministic judge, and a judge like that shouldn't leave folders behind.

The score report does lack a record of what it judged. It names the standard, the checks commit and the
checks' digest. It doesn't name the wheel's SHA-256 or its filename. Without them, two reports can't be tied
to the same bytes. The report's schema already accepts both fields, and step B1 adds them.

Part D's rule that model input is untrusted does apply to miri. A model may have written the wheels and
metadata miri reads. miri's discovery server already labels what it returns as untrusted. Its producer server
doesn't yet (decision D15).

## 8. The decisions

The owner accepted every recommendation on December 20, 2026. D4 became MIRI-MCP, a family that judges any
MCP server with or without a CLI. For D6, the owner's own account gives the other repos' CI access until
miri-py goes public. The plan has the full text of each decision.

| | Decision | Decided |
|---|---|---|
| D1 | What miri judges in another tool's build | The CLI family once it can target them, then MCP checks; the wheel checks as a report until D5 |
| D2 | Error codes | The standard's five as a floor, with documented extras; miri raises the five |
| D3 | CLI rules for any product | `--subject`, probes read from `--describe`, five rules loosened, 15 MUST rules added |
| D4 | MCP checks | MIRI-MCP, a new upstream family for any MCP server; arghos drafts it, miri writes the rules |
| D5 | A tool nobody imports | A declared tool kind, and five checks made conditional, upstream |
| D6 | Installing miri in other CI | The owner's account until miri-py goes public, which is planned soon |
| D7 | `uses_model` | Proposed with `open_world` and `error_codes` for the next describe schema |
| D8 | The sandbox profile's format | One small JSON document per tool, a convention first |
| D9 | Run records | None; the report gains the wheel's digest instead |
| D10 | Guard the judge | Refuse writes into it, and pin the checks package |
| D11 | The discovery server | Annotations, schemas and table rows; stays hand-written for now |
| D12 | Output schemas | Publish one per tool, from its payload model |
| D13 | Layout differences | Four changes to the standard; miri moves the rest after 0.14.0 |
| D14 | Verbs for free work | The guide adds a bare verb for free, read-only work; no renames |
| D15 | Untrusted text | The producer server labels project text, as the discovery server does |
| D16 | `schema_version` | The string `"1"` in all three tools |
| D17 | miri's identity | It names the channel it is actually on |
| D18 | `analyze_code` runs project code | Gate it behind a plan and mark it as running project code |

## 9. The steps, in order

The judge steps go first, because the other two tools wait on them. Figure 4 shows the order, each step's
size, and which steps are done.

![Three lanes: judge first, nine steps J0 to J7 and S1 totalling 15 to 21 days; the contract, seven steps totalling 6 to 7.5 days; and the layout, one step L1 of 6.5 to 9 days after 0.14.0. J0, J1, J2, S1 and C1 are green with a tick; J3, J4 and J7 are amber, built with work open; dashed steps wait on someone else](shared-layout/4-order.svg)

*Figure 4. The steps, with their size in working days and which are done.*

| Step | What it does | Status, December 23 |
|---|---|---|
| J0 | Corrects what is out of date | Merged (#96) |
| J1 | Guards the judge, and gates `analyze_code` | Merged (#97) |
| J2 | Brings the error codes in line, and keeps stdout clean under `--json` | Merged (#97) |
| J3 | Makes the CLI rules work on any product | Core merged (#97); `--profile` left for later |
| S1 | Adopts standard 0.10.0 | Merged (#97) |
| J4 | Writes the 15 missing CLI MUST rules | Five of seven parts built: four merged (#97), the lifecycle rules on this branch; history and interaction to do |
| J5 | Adds the MCP checks | Not started |
| J6 | Sends the proposals to the standard | Not started |
| J7 | Lets other repos' CI install miri | Merged (#97); the install proof in another owner's repository is open |
| C1 | Adds `uses_model` and `open_world` to `--describe` | Done in J4b (#97) |
| C2 | Publishes output schemas on the producer's tools | Not started |
| C3 | Brings the discovery server into the command table | Not started |
| C4 | Finishes the single command table | Not started |
| B1 | Adds the wheel's digest to the report | Not started |
| M1 | Keeps model SDKs out with a test, and labels untrusted text | Not started |
| X1 | Writes miri's own sandbox profile | Not started |
| L1 | Does the layout moves, after 0.14.0 | Not started |

Every step has a "done when" line in the plan, which a test or command can check.

The other two tools wait on these steps:

| Their step | miri's step |
|---|---|
| arghos T2: fail the build on a MUST | J2, J3 and J4, plus J5 and J7 |
| arghos C4: `uses_model` | J6, then C1 |
| arghos X1: the sandbox profile | decision D8 |
| arghos M1 and wayfinder D16: shipping `agent-metadata/` | J6, then a standard release |
| wayfinder step M: miri's score in the build | J3, J6 and J7 |

miri, in turn, waits on one thing from the other teams: arghos's draft of the MCP checks, its step T1. From
the standard body it needs four proposals accepted: the error-code floor, the tool kind, the next describe
schema and MIRI-MCP.

## 10. miri's own score

The wheel was built from `7c802a8` into a temporary folder and scored with `miri score`. The numbers come from
the JSON report, not the exit code.

| Run | Conformance | Health | Grade | MUST failures |
|---|---|---|---|---|
| Read-only | 98 (64 points assessed) | 99.8 | undetermined | none |
| With `--execute` | 99 (74 points assessed) | 99.8 | undetermined | none |

The one failing check is MIRI-PY-045, a LOW: no precomputed code index ships in the wheel. Some checks couldn't
run here, which leaves the grade "undetermined":

- three need the network;
- four need a previous release to compare with;
- three need `--execute`, which the second run supplied.

All 43 checks are wheel checks. No CLI check runs under `miri score`, for miri or for anyone else.

miri's 98 depends on `miri build`, which generates the agent metadata into the wheel. A clean checkout built
with a plain `poetry build` scores 37, with 11 MUST failures. That is the position arghos and wayfinder are in
today.
