# Shared layout: miri, the judge, against the pattern its sister tools use

**Status, December 23, 2026: J0 is merged (#96). J1, J2, J3's core, J7, S1 and the first four of J4's parts merged in #97 (`e079913`), and C1 came with J4b. J4's lifecycle rules are built on `feat/shared-layout-j4-rules`; its history and interaction rules are next, after the type sweep (`docs/project/type-sweep/plan.md`). No other step has started. The owner decided D1 to D18 on December 20, 2026 (section 3).** Measured
December 20, 2026, on miri-py `main` at `7c802a8`, the merge that became release `v0.12.0`. Every `file:line`
points to that commit and was checked with a command. Paths are relative to the miri-py repo root unless they
are absolute.

**Brief.** wayfinder's note to the teams
(wayfinder's `memory-bank/tasks/shared-layout/note-to-teams.md`) and arghos's
note to miri (arghos's `docs/plans/shared-layout/note-to-miri.md`).

**Measured against.** The guide ("Tools for people and agents", version 7,
`.generated/plan-1/guide-cli-mcp-security-v7.pdf`); arghos's layout standard
(arghos's `docs/design/layout-standard.md`) and the test that holds its five rules
(arghos's `tests/unit/test_layout.py`); arghos's MCP blueprint
(arghos's `docs/design/mcp-blueprint.md`); and wayfinder's plan, the worked
example (wayfinder's `memory-bank/tasks/shared-layout/plan.md`).

**Starts from** miri's own earlier work, which it does not redo: the layout audit
(`docs/project/layout-audit.md`, steps L1 to L8 done), the MCP readiness audit and plan
(`docs/project/mcp-readiness-audit.md`, `docs/project/mcp-plan.md`), and release 0.12.0, which built the
producer MCP server those two planned.

**Companions.** The answers to the eight questions and the nine feedback points are in
`answers.md` beside this file. The owner's design doc, with figures, is `docs/project/shared-layout.md`, and
its PDF is `docs/project/shared-layout.pdf`.

## The short answer

- miri is deterministic from end to end, and uses no language model. No tracked file imports a model
  SDK, and no runtime dependency is one (`pyproject.toml:33`: "a linter ships no LLM SDKs"). Scored three
  times, the same wheel gave byte-identical reports apart from `generated_at`, read-only and with
  `--execute` alike. The only inputs miri doesn't control are the ones it is asked to take in: the network
  under `--network`, and the project's own code under `--execute` and `build`.
- miri is a different kind of tool from the other two. It calls no model, keeps no run, and its job is
  to judge. Parts A and C fit it; parts B and D mostly don't, and where they don't, this plan says what
  should take their place.
- miri cannot judge the other two tools today. `miri score` runs only the 43 `MIRI-PY` wheel checks.
  The CLI family runs only on miri's own CLI, 11 of its 24 rules name miri's commands or codes, and 19 CLI
  checks have no rule at all. No family checks a producer MCP server: the `surface` family checks only miri's
  own discovery server. miri's own error codes disagree with its
  standard. Fixing that is the first thing miri owes the others, and it comes before any of miri's own
  layout work.
- An agent can write into the judge, and can run project code without a token. Over MCP it can make
  miri write its fixed outputs into miri's rules folder and into the vendored checks package, and it
  approves its own runs. `analyze_code`, marked read-only and ungated, runs the project's own `setup.py`
  through the packaging tools it calls (reproduced: a marker file appeared, and so did `build/`). With its own
  file tools an agent can rewrite anything; nothing in miri stops it. The checks package fails closed on a
  change but is compared only with itself.
- miri's own wheel scores 98 read-only and 99 with `--execute`, with no MUST failure.
- The plan is about 27.5 to 37.5 working days in 17 steps. Of those, 15 to 21 days are the judge steps
  arghos and wayfinder wait on. From them, miri waits only on arghos's draft of the MCP checks (its step
  T1). From the standard body it needs four proposals accepted: the error-code floor, a declared tool kind,
  the next describe schema, and MIRI-MCP.

## 1. What the guide gets wrong, or no longer gets right, for miri

From a full read of Parts I, II and IV and sections 21 and 22, checked against the code. Ranked by how far
each would mislead someone building on miri.

1. **"The standard has no linter yet, so both tools below were checked by hand"** (p43, section 25). miri has run CLI checks since v0.8.0 (`f1c99fb`, "nineteen more cli rules"). At 0.12.0
   there are 24 rule files under `src/miri_py/features/score/engine/policy/rules/cli/`, run by
   `miri conformance --family cli`. The real limit is different: the subject is fixed to miri's own CLI
   (`src/miri_py/miri.yaml:24-26`), and most rules call miri's commands and expect miri's codes. The
   guide's conclusion, "check by hand", still holds, for that reason.
2. **miri is presented only as "the miri-cli standard"** (p1, p2, p39). `miri score` runs a different family,
   `python-wheel` (`src/miri_py/miri.yaml:10`), which is where arghos's and wayfinder's score of 19 came
   from. None of the CLI checks ran on either wheel. A reader who adopts "Miri Core" from the guide and then
   runs `miri score` gets a number about agent-metadata for an importable library, not about Core.
3. **"Put the contract … in a small shared package, so wayfinder … and miri use the same thing"** (p29,
   section 14; figure 17, p40). miri calls no model: no tracked file imports a model SDK
   (`git grep` for `anthropic`, `openai`, `pydantic_ai`, `litellm`, `claude_agent_sdk`: none), and
   `pyproject.toml:33` says "a linter ships no LLM SDKs". The owner has since decided the tools share no code.
4. **"arghos is already the reference implementation, so copy its `meta/` package"** (p45). No tool has been
   shown Core-conforming by a linter. miri's run against its own CLI is graded `undetermined`: 24 passed,
   19 skipped for want of a rule (`miri conformance --family cli --json`).

Where the guide's general advice does not fit miri, with the change proposed for version 8:

5. **Section 3, two kinds of code** (pp7-8). miri's risky code is a third kind: the code under judgment,
   which miri runs but did not write. `score --execute` runs a wheel's examples and `build` runs the
   project's build backend. `src/miri_py/features/score/engine/subprocess_runner.py:4-9` says it is
   "NOT a sandbox and NOT a security boundary". Proposal: name that third kind, and mark it per command,
   which the standard's `destructive` (section 6.4) already does.
6. **Sections 4 and 5, run folders** (pp9-10). miri keeps the last score in memory on purpose
   (`src/miri_py/core/mcp/reports.py:1-7`) and puts its lasting record inside the wheel
   (`build --attest`, `src/miri_py/features/score/engine/receipt.py`). Proposal: run folders are for runs
   that cost money or time; every report, kept or not, records the judge and a digest of every input. miri's
   report has the first and lacks the second (section 2B).
7. **Section 6, paging** (p11). The guide asks for `offset`/`limit`/`total`/`next_offset`. The MIRI
   discovery contract and MCP's own list paging use an opaque `cursor`, `next_cursor` and `truncated`.
   miri's context server accepts a cursor but has never had to page. Proposal: cursor paging.
8. **Section 6, the gate** (p11). The guide's second gate is `max_cost`. miri spends nothing; its gate is
   writing into a project or running its code, and its token binds the contents of every file the run
   reads (`src/miri_py/core/mcp/fingerprint.py`). Proposal: say "has a blast radius" for "spends", and require
   the token to bind its inputs' contents.
9. **Sections 1 and 2, one server, one package** (pp4-6). miri ships two MCP servers (`miri serve`, on the
   SDK; `miri mcp`, hand-written JSON-RPC at protocol 2024-11-05) and two import packages in one wheel
   (`miri_py`, `miri_framework`; `pyproject.toml:74-77`).
10. **Sections 21 and 22, the sandbox** (pp37-38). miri has no Dockerfile. Its egress can't be a fixed list,
    because `score --network` fetches URLs the judged package declares (guarded in code instead:
    `src/miri_py/core/http.py:1-12`). Its plugin runs the opened project's own `.venv` copy of miri
    (`plugins/miri/bin/miri_mcp.py:39`), which is the guide's workspace-trust problem (section 18).
11. **Section 24** asks for Python 3.12+. miri supports 3.11 (`requires-python = ">=3.11"`); a judge must run
    wherever the wheels it judges are built. Sections 13, 14 and 23 (models, Pydantic AI, spend keys) don't
    apply to miri; proposal: mark them "only for a tool that calls a model".

What miri's experience adds that the guide leaves out: how the judge is pinned and whether its checks are
right (section 2 and step J1); that the three tools' error codes already disagree (section 2C); that a confirm
token must bind the contents of what a run reads; that a stray `print` or `sys.exit` kills a stdio server
(`docs/project/mcp-readiness-audit.md`, findings F2 and F6); that an error's suggestions must name the caller's
own actions (an MCP error once told the agent to run `miri run_status --help`); that a report should name the
next step and say plainly when there is none (`first_move`); and that a plugin should still connect when its
server's extra is missing.

## 2. Where miri stands

### A · Package layout, against layout-standard.md

All the moves from miri's own layout audit are done (L1 to L8): 9 features under `src/miri_py/features/`,
`app/cli.py`, `app/mcp/` and `core/mcp/`. What is left is the inside of each feature, `data/`, and what still
sits at the package root.

| What the standard asks | What miri-py has today | What is missing |
|---|---|---|
| `app/` assembles: `app/cli.py` registers each feature's commands; `app/mcp/` gathers tools | `src/miri_py/app/cli.py:205-243` adds 17 commands; `src/miri_py/app/mcp/tools.py:34-41` imports eight features' `mcp` | Nothing |
| `core/mcp/` holds what every tool uses | `src/miri_py/core/mcp/{arguments,background,confirm,fingerprint,reports,workspace}.py` | Nothing. `reports.py` serves only score |
| `core/cli/` holds what every command uses | No `core/cli/`. The plumbing is `src/miri_py/core/service_bridge.py`; the envelope and context come from `miri_framework/cli/output.py` and `context.py` | `core/cli/` |
| `features/<f>/models.py` | 0 of 9 at the feature root. Records sit in services (`src/miri_py/features/init/service.py:121`, `generate/service.py:58`, `build/service/models.py:99`, …); score's live in `miri_framework.reporting`, reached through copy shims | A `models.py` per feature, or a written rule that a feature's records may live in the framework |
| `features/<f>/mcp.py` | 8 of 9. consume's server is the framework's (`miri-framework/src/miri_framework/mcp/server.py`), started by `features/consume/cli/mcp.py` | `consume/mcp.py`, or a recorded exemption |
| `features/<f>/report/` | 0 of 9. Report code is in `score/cli/render.py` (529 lines), `consume/cli/render.py` (541), `build/cli/reporting.py`, `analyze/service/report.py`, `validate/engine/reporting.py` | `report/` in the five features that render |
| `data/`, one loader per folder | No `data/`. Package data sits in 11 places. `schemas/` is read from 7 sites with no loader. Three include lines name paths that no longer exist (`pyproject.toml:88-90`) | `data/` with loaders; the three dead include lines removed |
| The root holds only `__init__`, `app`, `core`, `data`, `features`, `models` | 10 more: `__main__.py`, `_aliases.py`, `_framework.py`, `_miri.py`, `_version.py`, `constants/`, `docs/`, `examples/`, `linter/` (47 modules, 10,869 lines, deleted in 0.14.0), `templates/` | Most go with `data/` and 0.14.0; `_miri.py` and `agent-metadata/` need the standard to allow them (decision 13) |
| Rule 1: `core/` imports no feature or `app/` | 0 violations | Nothing |
| Rule 2: features meet only through `__init__`, along a listed edge | 2 statements without an edge, `src/miri_py/features/validate/cli/run.py:23,422`, listed `PENDING` until 0.14.0. `linter/` makes 13 more cross-feature imports, which go with it | Already planned for 0.14.0 |
| Rule 3: a front end imports only its service, models, report, `core/cli`, `core/mcp` | **50 import statements in 22 of 30 front-end modules** fall outside that. miri's own test (`tests/unit/test_layout.py:486-493`) sees only "a CLI imports its engine", and misses `src/miri_py/features/score/mcp.py:28`, which reads four engine constants through `score/__init__.py:14-18` | `models.py`, `report/`, `core/cli/`, and a test as strict as arghos's |
| Rule 3: the engine never imports a front end or the service | 0 violations (`tests/unit/test_layers.py:51-56`) | Nothing |
| Rule 4: only the server's start command imports `app/` | `src/miri_py/__main__.py:9` also does; `app/mcp/extra.py:13,14`, `server.py:37`, `resources.py:24` and `tools.py:27` import `_version`, `constants` and `features.meta` | `__main__` named as an allowed importer (decision 13); two constants moved to `core/` |
| Rule 5: each tool returns what its command prints | 13 producer tools compared (`tests/integration/test_mcp_contract.py:217-249`). The context server's 8 tools have no parity test | A decision on the context server (decision 11) |
| Tests mirror the package | `tests/unit/features/` holds 3 of 9 features; the rest sit by layer | `tests/unit/features/<f>/` |

Two more findings that a table hides:

- miri_framework is a second package that holds much of the standard's `core/`. It ships in the same
  wheel (`pyproject.toml:74-77`), never imports `miri_py`, and 95 `miri_py` modules import it. arghos's test
  reads only `arghos.*` imports and miri's exempts the framework (`tests/unit/test_layout.py:25-26`), so no
  layout rule sees those imports. 16 shims copy names into it, which the standard's adoption step 4
  advises against.
- miri's earlier audit is out of date. `docs/project/layout-audit.md:3` says nothing has moved, while its
  own status notes record L1 to L8 done. Line 4 and `tests/unit/test_layout.py:4` cite
  `arghos/docs/layout-standard.md`, now `arghos/docs/design/layout-standard.md`; `mcp-readiness-audit.md:7`
  cites the blueprint's old path the same way. `CLAUDE.md:61` points to `linter/scoring/`, now a shim.

### B · Workspace and run records

miri keeps no run. That is mostly right for a free, deterministic judge, and this plan keeps it so; what it
lacks is a digest of what it judged.

| What the standard asks | What miri-py has today | What is missing |
|---|---|---|
| A workspace chosen by `-C`, an env var or the cwd | The producer server serves one project: `-C`, else `CLAUDE_PROJECT_DIR`, else the cwd (`src/miri_py/core/mcp/workspace.py:98-130`). miri owns no data folder, only caches under `~/.cache` | Nothing, for a judge (decision 9) |
| One folder per run, named by its UTC start | None. `score --json` goes to stdout; `-o` writes where the caller says; `--format pdf` defaults to a file in the cwd that a rerun overwrites (`src/miri_py/features/score/cli/score.py:60-61,438`). The MCP last report and background runs live in memory (`core/mcp/reports.py:6-7`, `core/mcp/background.py:22-24`) | An opt-in `--record DIR` (decision 9) |
| `schema_version` on every record | The string `"1"` on the score report, the CLI envelope, the receipt and `--describe` (`miri-framework/src/miri_framework/cli/output.py:29`) | Agent-metadata has a `$schema` URI instead, which is the standard's shape; the `analyze-code --output` file and the `mcp --log` lines have none |
| Provenance: the tool and what judged | `linter.version` 0.12.0; `checklist.standard_version` 0.9.0, `checks_commit_sha` `20af27dd…`, `content_sha256` `762c3ba9…` (measured) | These are read from the checks package's own manifest and never compared with miri's pin (judge section) |
| Provenance: input hashes | None. The report's `artifact` block has name and version only | **The scored wheel's SHA-256 and filename.** Without them two reports can't be tied to the same bytes |
| Provenance: settings, time | `run` = `{execution, network, previous_releases, profile, method}` and `generated_at` | Elapsed time; model, tokens and cost stated as none (part D) |
| Raw model output kept first | No model | N/A |

### C · CRUD over the CLI and MCP

The producer server fits the pattern; the context server predates it.

| What the standard asks | What miri-py has today | What is missing |
|---|---|---|
| Verbs `list_`, `get_`, `create_`, `put_`, `set_`, `delete_`, `plan_` | The 4 `plan_*` tools and the gated pairs (`src/miri_py/app/mcp/tools.py:210-280`). `score`, `check`, `validate`, `doctor`, `conformance` and others are free read-only computations that fit no verb. The context tools sit behind a `miri_` prefix | A "free action" form in the verb set (decision 14), not renames |
| Every MCP read has a CLI twin | 13 of the 14 producer read tools have one, held by `tests/integration/test_mcp_contract.py:217`. No twin: `run_status`, the two resources, and 7 of 8 context tools | CLI reads for the last score and a project's agent-metadata; the context tools' twins |
| An `outputSchema` on every tool | **0 of 19 producer, 0 of 8 context.** The producer drops it on purpose (`src/miri_py/app/mcp/server.py:199-202,225`), though every result carries structured content | A schema from each payload model (step C2) |
| One table yields `--describe`, CLI markers, MCP annotations | Partly. `src/miri_py/constants/effects.py:16-29` feeds `--describe` and the producer's hints (`tests/unit/server/test_tool_table.py:132`). `openWorld` is typed per row; `idempotentHint` is never set; the `--describe` rollup counts a flag for `destructive` but not `mutating` (`miri-framework/src/miri_framework/cli/describe.py:426-428`); the context server is outside the table | `open_world` and `uses_model` in the table and in `--describe` (needs `cli-describe-v2`); the rollup made symmetric; the context tools in the table |
| Miri Core B: `--json` everywhere, clean stdout, the error envelope | All 17 commands take `--json`; the envelope carries `code`, `message`, `retryable`, `suggestions`. **But a usage error under `--json` prints Rich's usage block on stdout before the JSON** (`miri --json build --dry-run EXTRA`) | The stdout leak fixed (step J2) |
| The standard's error codes | 18 codes (`miri-framework/src/miri_framework/cli/output.py:60-91`). Only `CONFIRMATION_REQUIRED` is one of the standard's five, and it means something else: miri's `EXECUTE_NOT_CONFIRMED` is what the standard calls `CONFIRMATION_REQUIRED` | Decision 2 |

The error codes across the three tools and the standard:

| Meaning | Standard | miri | arghos | wayfinder |
|---|---|---|---|---|
| Bad input | `VALIDATION` | `USAGE_ERROR`, `VALIDATION_ERROR`, `INVALID_PACKAGE_PATH` | `VALIDATION` | `VALIDATION` |
| Try again | `TRANSIENT` | `BUSY`, `UPDATE_CHECK_UNAVAILABLE` | `TRANSIENT` | `TRANSIENT` |
| A flag or command was removed | `FLAG_REMOVED` | `SURFACE_REMOVED` | `FLAG_REMOVED` | none |
| Needs the person's yes (a flag) | `CONFIRMATION_REQUIRED` | `EXECUTE_NOT_CONFIRMED` | `CONFIRMATION_REQUIRED` | defined, but no flag raises it |
| Needs a plan's token (MCP) | none | `CONFIRMATION_REQUIRED` | `CONFIRMATION_REQUIRED` | `CONFIRMATION_REQUIRED` |
| Credentials | `AUTH` | none | `AUTH` | `AUTH` |
| Not found | none | `INVALID_PACKAGE_PATH` | `RESOURCE_NOT_FOUND` | `RESOURCE_NOT_FOUND` |
| A bug | none | `INTERNAL_ERROR` | `INTERNAL` | `INTERNAL` |
| The tool's own | | 9 more (`INIT_FAILED`, `BUILD_FAILED`, …) | none | `HARNESS_ERROR` |

`schema_version` is the string `"1"` in miri and arghos, and the integer `1` in wayfinder, which miri's rule
for MIRI-CLI-013 would fail (`matches` applies only to a string).

### D · Model calls and deterministic code

**miri-py calls no language model, and it is deterministic.** Measured: three read-only scores of the same
wheel (`miri_py-0.12.0`, SHA-256 `0ca372dd…`) gave reports whose SHA-256, taken with `generated_at` removed, was
`eeaf4c07…` each time; three `--execute` scores gave `69b52c13…` each time. Its non-deterministic inputs are
opt-in and named: `--network` fetches what the judged package declares, and `--execute` and `build` run the
project's own code, which may not be deterministic. No tracked file imports a model SDK, no runtime dependency is one, and
the only outbound HTTP is `src/miri_py/core/http.py` (HTTPS only, public addresses only), used by the network
checks and `check-update`. `openai` and `google-generativeai` sit in the dev group (`pyproject.toml:122-123`),
imported only by the gitignored `validation-frameworks/` folder.

| What the standard asks | What miri-py has today | What is missing |
|---|---|---|
| One gate for model calls, held by an import rule | No calls, so no gate | A test that keeps model SDKs out of `src/` and `miri-framework/src/`; the two dead dev dependencies dropped |
| A model writes; deterministic code judges | miri's whole job | Nothing |
| Each record and command names its model | Nothing says "no model" | `uses_model: false` per command; the report's `run` says no model |
| Front ends call no model | True | Nothing |
| Model input is untrusted | Applies to everything miri reads, which a model may have written. The fetcher refuses private addresses; the context server labels documents "publisher-authored, untrusted data" (`miri-framework/src/miri_framework/mcp/server.py:95-97`) | **The producer server marks nothing as untrusted**, though it returns project-written text. A judged wheel can exempt any example from `--execute` by putting a credential placeholder in it (`src/miri_py/features/score/engine/implementations/execution.py:126-129`) |
| No model can write its own judge | See below | See below |

### The judge: can anything write miri's specs, rules, scoring code or records?

miri has no model, so the question is whether an agent driving miri can. The answer has the same shape as
arghos's.

| An agent can | Through | What stops it |
|---|---|---|
| Put miri's output files inside miri's rules folder, when `miri serve` serves the miri-py repo | `generate(output_dir="src/miri_py/features/score/engine/policy/rules/python-wheel")`: the plan is accepted and a token issued. Reproduced with `miri --json generate . --dry-run --output-dir …` | Nothing. It is harmless only because the loader reads `*.yaml` and generate writes `.json` and `.md` |
| Put files inside the vendored checks package | `generate(output_dir=".venv/lib/python3.13/site-packages/miri_standard_checks/checks")` | Detection: the package's self-digest breaks and miri refuses to score (`miri-framework/src/miri_framework/engine/families.py:251-256`). It fails closed |
| Rewrite miri's `pyproject.toml` `[tool.miri]` tables, `_miri.py`, `examples/quickstart.py` and its docs | `init(force=True)`; `generate` rewrites `_miri.py` | Only that the content is miri's template, not the agent's |
| Approve its own run | It calls `plan_*` and receives the token itself | Nothing in code. The token stops a changed run, not an unapproved one; the person's yes is prose in the server's instructions (`src/miri_py/app/mcp/server.py:86`) |
| Write rule YAML, check code, `miri.yaml` or the checks package and its manifest | Its own file tools | Nothing in miri. The checks package compares itself only with itself; miri never compares `checks_commit_sha` or `content_sha256` with its own pin (`scripts/sync_checks.py:116`) at run time |
| Run code that writes anything the user can | `build` runs the project's build backend; `score_execute` runs the wheel's examples | The token and the person. The plan lists what miri writes, not what that code writes, and says so |
| Run project code with no token at all | `analyze_code`, marked `readOnlyHint: true` and ungated, runs packaging tools that execute the project's `setup.py`. Reproduced with `miri --json analyze-code <dir>` on a project whose `setup.py` writes a marker: the marker appeared, with a `build/` folder | Nothing. `--describe` also marks `analyze-code` neither mutating nor destructive |

What holds: no MCP tool takes file content; no gated tool writes a `.yaml`; a write into the checks package
stops scoring instead of changing it; the health profile is recorded and cannot move conformance; tokens can't
be forged or reused for other arguments. No test covers serving the miri-py repo itself.

### miri's own score

Built from `7c802a8` with `miri build --project-path . --output-dir <temp>` and scored with `miri score` on
the result. Read from the JSON report, not the exit code.

| Run | Conformance | Denominator | Health | Grade | MUST failures | Fails |
|---|---|---|---|---|---|---|
| Read-only | 98 | 64 | 99.8 | undetermined | none | MIRI-PY-045 (LOW): no code index ships |
| `--execute` | 99 | 74 | 99.8 | undetermined | none | MIRI-PY-045 |

The wheel's SHA-256 was `0ca372dd…c320b8`. Checks were skipped without a result: 3 need the network (005,
026, 027), 4 need a previous release (030, 034, 041, 043), and 3 need `--execute` (015, 036, 040), which the
second run assessed. The MUST checks among the unassessed ones leave the grade "undetermined". All 43 are
`MIRI-PY`; no `MIRI-CLI` check runs under `miri score`, for miri as for the others.

miri's 98 depends on `miri build`, which generates the agent metadata into the wheel. A clean checkout of
`7c802a8` built with a plain `poetry build` scores **37 with 11 MUST failures** (006, 007, 008, 018 to 023,
029, 033): the same position as arghos and wayfinder.

## 3. Decisions

**Decided December 20, 2026.** The owner accepted every recommendation below. Three answers add to them. MIRI-CLI judges any CLI in any language, so D3's extra details come from a standalone file, not `pyproject.toml`. D4 is MIRI-MCP, which judges any MCP server with or without a CLI (miri-standard#33). For D6, the owner's own account gives the other repos' CI access until miri-py goes public, which the owner plans soon. The work is tracked in miri-py #95, one issue per step (#79 to #94), and the proposals in miri-standard #30 to #36.

Each decision has a recommendation. Decisions 1 to 8 answer the questions arghos and wayfinder
put to miri (`answers.md` has the long form); 9 to 18 are miri's own.

### D1 · What miri judges in another tool's build

Today only `MIRI-PY` runs (`miri score`), and it was
written for libraries agents import. Recommended: the CLI family, once its rules can target another tool
(D3), is what gates the other two tools' builds; MIRI-MCP (D4) joins it when it exists. `MIRI-PY`
stays a report for them until D5 lands, then gates too.

### D2 · Error codes: the code or the standard?

The standard is right on the five codes it names, and
miri's list predates its table by 73 minutes (`37f7a7d`, 2026-08-20 23:02; the spec table `691161f`,
2026-08-21 00:15, both -0700) and was never re-aligned. The spec's table is silent on whether a tool may add
codes; the check text for MIRI-CLI-013 already allows "a closed, documented set" per tool. The proposal
makes that explicit in the spec. Recommended, both sides:
- The standard says the five are a floor: a tool raises each where it applies, may add documented
  UPPER_SNAKE codes of its own, and never gives a standard name another meaning. It also adopts
  `RESOURCE_NOT_FOUND` and `INTERNAL`, which arghos and wayfinder already use.
- miri raises `VALIDATION` for bad input (today `USAGE_ERROR`, `VALIDATION_ERROR`,
  `INVALID_PACKAGE_PATH`), `TRANSIENT` for `BUSY` and an unreachable update check, `FLAG_REMOVED` for
  `SURFACE_REMOVED`, and `CONFIRMATION_REQUIRED` for `EXECUTE_NOT_CONFIRMED`. Its own codes stay for
  situations no standard code covers (`BUILD_FAILED`, `GENERATION_FAILED`, …).
- "Codes are never renamed" (`output.py:63`) is kept honest by a code-specific field, which the spec
  allows (`cli-lifecycle-specification.md:115`): for one minor release the error carries
  `legacy_code` with the old name. The README table lists both.
- miri fixes `changelog --since not-a-version`, which answers `ok: true`; by MIRI-CLI-013's own
  definition that is a failure, while miri's rule passes it.

### D3 · CLI rules that any product can pass

Recommended, three parts:
- `miri conformance --family cli --subject <argv…>` points the family at another program. Today the
  subject is fixed in `src/miri_py/miri.yaml:26`, and nothing can change it.
- Rules read what to run from the subject's `--describe` (a read-only command, a command with
  `--json`, a deprecated surface), and induce a failure with an unknown option, which every CLI has. What
  `--describe` can't say (a removed surface to call, the tool's own codes) comes from a small
  standalone file the subject names (for example `miri-cli.toml`). A CLI in another language has no `pyproject.toml`.
- The five rules that ask more than their checks do are loosened to the definition: 001 (Click's usage
  line, where the check is about POSIX parsing), 003 (expects `miri`), 015 (`update_check`), 016
  (`pkg:pypi`) and 040 (at least one destructive command).
- What a product must offer, then: `--help`, `--version`, a `--describe` valid against
  `cli-describe-v1`, `--json` with the error envelope on every command, the `check-update` and
  `changelog --since` commands the standard names, and the table for what `--describe` can't say.
- Fifteen CLI MUSTs have no rule, so the family's verdict is `undetermined` for every product, miri
  included. "Fail the build on a MUST" works on the 24 rules that exist; "conforming" needs the 15
  (step J4).

### D4 · MCP checks

No family checks a producer server: nothing reads confirm tokens, background runs,
annotations or `outputSchema`. Recommended: a new upstream family, MIRI-MCP, that judges any MCP server on its own, with arghos drafting the definitions
from its server (its step T1) and miri writing the operator and rules. Before that, one cross-check
needs no new standard: each tool's MCP annotations agree with its `--describe` marks.

### D5 · A tool that people drive, not import

A lifecycle-only tool wheel scores 60 and still fails
007, 008 and 014, plus 015 and 036 with `--execute` (a probe wheel; the brief's set exactly). The
standard already has the mechanism: a check marked `conditional` leaves both sides of the score when
its condition doesn't apply (`schemas/check-v3.json:93-95`). miri can't make a check conditional
itself: the definitions are upstream and integrity-checked. Recommended: propose a declared kind
(`"artifact_kind": "tool"` in `lifecycle.json`) and make those five checks conditional on "a library".
Until the standard releases it, the other tools report `MIRI-PY` and don't gate on it.

### D6 · Installing miri in another repo's CI

miri-py is private, its release wheel 404s without a
token, and arghos and wayfinder live under another GitHub owner, so a repo token can't reach it.
Options: a fine-grained token from the `miri-whl` owner with read access to miri-py's contents, stored in
each repo; or publish the wheel on the public index miri already runs (`https://miri-whl.github.io/simple/`,
which serves `miri-standard-checks`). A Python wheel carries its source (this one holds 383 `.py`
files), so publishing the wheel makes miri's code public. Recommended: the token while miri-py stays in
incubation; publish when the owner ends it. Either way, fix a contradiction: miri calls itself
`open-source` and `pkg:pypi`, and checks PyPI for updates, where it isn't, so `check-update` always
warns of a 404.

### D7 · `uses_model` in `--describe`

The schema's command object is closed
(`cli-describe-v1.json:134,148`), and miri's own test validates against it. Recommended: one upstream
proposal for the next describe schema carrying `uses_model`, `open_world` and an `error_codes` list
(which D2 and D3 also want). miri publishes `uses_model: false` on every command once it is accepted.

### D8 · The sandbox profile's format

The standard has none; it only says to run an untrusted artifact
under outside confinement (`miri-agent-metadata-specification.md:1054-1059`). Recommended: one small
JSON document per tool, `{schema_version, tool, read, write, network, programs, env}`, printed by
`--print-config --sandbox <runtime>` and rendered into each runtime's own form. It stays a convention
among the three tools until it proves itself, then goes to the standard.

### D9 · Run records

Recommended: no `runs/` folder. A free, deterministic judge that runs in CI and hooks
shouldn't leave folders behind. Instead the report records what it judged: the wheel's SHA-256 and
filename, the elapsed time, and that no model ran. The schema already allows the fields
(`lint-report-v1.json`: `artifact` takes extra properties).

### D10 · Guard the judge

Recommended: a gated tool refuses any planned write inside an installed
package, a `site-packages` or `.venv` under the project, and, when the project is miri itself, its
rules, scoring code and `miri.yaml`. And miri compares the checks package's commit and digest with
constants that `make sync-checks` writes, failing closed on a mismatch, so a rewritten manifest no
longer passes. The person's yes can't be enforced inside miri: the agent holds the token. That belongs
to the sandbox profile (D8), which mounts the judge read-only.

### D11 · The context server (`miri mcp`)

Hand-written JSON-RPC, protocol 2024-11-05, no annotations, no
schemas, outside the command table. Recommended: give its 8 tools rows in the table, annotations and
output schemas, and keep it hand-written for now; it is the framework's server, meant to leave with it.
Moving it onto the SDK is a later choice.

### D12 · `outputSchema` on the producer's tools

It is dropped on purpose today (`server.py:199-202`).
Recommended: publish one from each payload model; for `score`, the lint-report schema.

### D13 · Where miri's layout and the standard should differ

Recommended changes to the standard: allow
`_miri.py` at the package root (`miri generate` writes it, so every tool that ships metadata would
otherwise fail arghos's root test), and name `agent-metadata/` there too (miri's own MUST check requires
it; arghos's test passes it today only because it has no `__init__.py`); allow `__main__.py` to import
`app/`; treat `miri_framework` as the outside half of `core/`, with a listed set of names a front end may
take from it; let a feature's `models.py` re-export framework records through aliases. miri moves the rest
(`data/`, `models.py`, `report/`, `core/cli/`, `constants/`) after 0.14.0 deletes `linter/`, so that
nothing dead gets moved.

### D14 · Verbs for free work

`score`, `check` and `validate` fit no verb in the guide's set, and arghos
and wayfinder have the same gap. Recommended: the guide adds "a bare verb is a free, read-only
computation that returns a record". No renames: a rename is a deprecation on all three tools.

### D15 · Untrusted text on the producer server

Recommended: the server's instructions and the
agent-metadata resources say that project text is the project's, as the context server already does.

### D16 · `schema_version`'s type

Recommended: the string `"1"`, which the standard's schemas match and
miri and arghos use. wayfinder changes; miri's rule 013 already fails an integer.

### D17 · miri's own identity

Follows D6: `--describe`'s purl, distribution and `update_check` name the
channel miri is actually on. While it is private, that means `private` and an update check that works.

### D18 · `analyze_code` runs project code

Its packaging tools execute the project's `setup.py`, yet the
tool is ungated and marked read-only. Recommended: mark `analyze-code` as running project code
(`destructive`, as the standard's section 6.4 defines it), and gate the MCP tool behind a plan and a
token, like `build`. Part of step J1.

## 4. Steps

Each step has a size in working days, what it waits on, and a "done when" that a test or command can check.
The J steps make the judge right, and arghos and wayfinder wait on them. They go first.

### Step J0 · Corrections (half a day)

Fix what is out of date: the layout audit's status line and its arghos path (`docs/project/layout-audit.md:3-4`),
`tests/unit/test_layout.py:4` and its stale docstring (`:17-23`), `mcp-readiness-audit.md:7`, `CLAUDE.md:61`,
the checks pin in `docs/install.md:111-114` (says 0.8.0; the pin is 0.9.0), the three dead include lines in
`pyproject.toml:88-90`, and the unused `openai` and `google-generativeai` dev dependencies.

**Done when:** `git grep -n "docs/layout-standard.md\|docs/mcp-blueprint.md"` finds no old arghos path,
and a new test that globs every `include` path in `pyproject.toml` finds at least one file for each.
(`poetry build` stays silent about an include that matches nothing, so it can't be the check.)

**Status:** merged in #96 (`6b0f225`); the test is `tests/unit/test_every_include_ships_a_file.py`.

### Step J1 · Guard the judge (1.5 to 2 days, D10, D18)

`Workspace.refuse_writes_into_judge` beside `refuse_writes_outside`, called by the plan of every gated tool;
the checks package compared with pinned constants at load time; a test that serves the miri-py repo itself;
and `analyze_code` gated behind `plan_analyze_code`, with `analyze-code` marked destructive.

**Done when:** `plan_generate` with an `output_dir` in `policy/rules/` or `.venv/` is refused with the
bad-input code (`USAGE_ERROR` today, `VALIDATION` after J2), a test proves it; a checks package with a
rewritten manifest makes `miri score` refuse to run; and `analyze_code` without a token is refused with
`CONFIRMATION_REQUIRED`, leaving a project whose `setup.py` writes a marker unchanged.

**Status:** merged in #97 (`e079913`). The refusals are tested in `tests/unit/server/test_workspace.py`,
`tests/integration/test_mcp_serves_miri_itself.py` and `tests/integration/test_mcp_gated.py`; the pin lives in
`miri.yaml` and is tested in `tests/integration/test_checks_pin.py`. The marker test also found what runs the
project's code: the deprecated miri row (`pip wheel`) and pyroma, and no other tool.

### Step J2 · Error codes and a clean stdout (1.5 to 2 days, D2)

The five standard codes, `legacy_code` for one minor release, `VALIDATION` for a malformed `--since`, the
README table, rules 013 and 033 accepting the standard's codes, and the usage text that a `--json` usage
error prints on stdout.

**Done when:** `miri --json build --dry-run EXTRA` prints one JSON document on stdout with code
`VALIDATION`; `miri --json changelog --since not-a-version` answers `ok: false`; `miri conformance --family
cli` still passes 24 of 24.

**Status:** merged in #97 (`639c579`, merge `e079913`); the checks are in `tests/unit/cli/test_errors_follow_the_standard.py`.
The owner decided on December 22 that `legacy_code` ships in 0.14.0 and goes in the next minor release.

**Settled December 21 by the standard (#30, for 0.10.0):** `CONFIRMATION_REQUIRED` covers both a missing MCP
confirm token and an unconfirmed `--execute`, so `EXECUTE_NOT_CONFIRMED` becomes it, with `legacy_code`.
`RESOURCE_NOT_FOUND` and `INTERNAL` stay out of the five; a tool declares them as its own codes. The error envelope gets its own specification and schema: `standards/error-envelope.md` and
`schemas/error-envelope-v1.json` (corrected December 21; an earlier note here said `cli-error-v1.json`). The
schema is pushed on the standard's `release/0.10.0` and won't change shape, so J2 can start now. Rule 013
validates against it, and it also accepts a code a specification refines (`error-envelope.md` §6). The
Discovery Contract refines two: `INVALID_INPUT` refines `VALIDATION`, and `UNAUTHENTICATED` refines `AUTH`.
Rule 013 must not fail a surface that raises either.

### Step J3 · CLI rules any product can pass (3 to 4 days, D3)

`--subject`, rules that read `--describe`, the standalone file, and the five loosened rules. Run it
read-only against arghos and wayfinder and record what each passes. The subject is the tool's console
script: neither arghos nor wayfinder has a `__main__`, so `python -m <tool>` fails. wayfinder has no
`--describe` yet, so most rules can't probe it until it adds one; the run will say so rather than pass it.

**Done when:** `miri conformance --family cli --subject arghos --json` runs and reports per check; miri still
passes all it passed; a test runs the family against a fixture CLI that is not miri.

**Status:** core merged in #97 (`e079913`); `--profile` is built on `feat/j3-j4-conformance-finish` (see December 26 below). `miri conformance` takes `--subject` and `--declarations`. A cli rule
chooses its commands from the subject's `--describe` (`command`, `each`), and `miri-cli.json` ships with a JSON
Schema, `miri-cli-v1.json`. The five rules are loosened to their checks, and eleven more no longer call
commands only miri has (004, 005, 009, 010, 011, 013, 014, 017, 018, 033 and 039). 041 looked for
`destructive`; it now reads `mutating`. wayfinder has a `--describe` now. The runs below are from December 22,
read-only:

| Subject | Passed | Failed | Not applicable |
|---|---|---|---|
| miri | 24 | 0 | 0 |
| arghos 0.10.1 | 23 | 0 | 1 (033: it declares no removed surface) |
| wayfinder at `4072d9f` (branch `feat/layout-crud`, after its 0.1.0 tag) | 21 | 2 (025 and 029: no `check-update`, no `changelog`) | 1 (033) |

On December 22 wayfinder's owner decided to build both commands to the standard's text, as wayfinder's step V.
It comes after wayfinder's step U, and an open decision there (D21) picks where `latest` comes from.

Of the December 21 additions, J3 builds `miri-cli.json`, rule 033's condition, `--json` before the subcommand
and rule 016's `pkg:generic`. On December 22 the owner accepted every choice in this status as built, kept the
report's format name `conformance-preview-2`, and left `--profile` for a later change. The owner also had
`--describe` mark `--subject` destructive, since it starts another program. That marks `conformance` itself
destructive, as `--execute` marks `score`, so the read-only rules no longer call it. A command `--describe` marks mutating runs only
with `--help`. A read-only command also gets an option no CLI has, and every CLI refuses that before doing any work.
Rule 009 checks that each read-only command honours a root `--json`, the place the check's remediation names.
The MCP `conformance` tool takes no subject: an agent can't use it to start an arbitrary program. Two files hold the tests.
`miri-framework/tests/framework_suite/unit/test_cli_subject.py` runs every rule against a fixture CLI, fixcli. Each
rewritten rule fails on a broken variant of it. `tests/unit/features/meta/test_conformance_subject.py` covers the
service and miri's own `miri-cli.json`.

**Added December 21, from wayfinder's and arghos's feedback (proposed; `answers-2.md`, items 1 and 3, and its section on arghos's feedback):**
- `--profile core|full`. Under `core`, the report counts only checks 001 to 024 and 039 to 043.
- The standalone file is `miri-cli.json`, in the format `answers-2.md` item 3 gives.
- A rule runs a product's command only with `--help`, or with `--dry-run` when `--describe` marks the
  command mutating. Nothing else runs until `--describe` can say which commands spend.
- Rule 033 honours the standard's condition (`conditional: true`): not applicable when `removed_surfaces` is
  missing or empty.
- `--json` goes before the subcommand in every argv, until arghos's usage errors honour it after one.
- Rule 016 accepts `pkg:generic` with a `repository_url`, as the CLI spec allows
  (`cli-lifecycle-specification.md:138,451` on `release/0.10.0`). Ship it in the same week as the
  standard's #37 fix to MIRI-PY-019, 020 and 023, so no adopter finds one side fixed and the other not.

**Status, December 26:** `--profile core|full` is built, with `full` as the default. Core is checks 001 to 024 and
039 to 043, the ranges in the standard's `linter-checklist.md` under "Conformance Profiles". The extension check
CLIX-001 is in neither range, so Core leaves it out. Under `core` the runner starts only those 29 rules, so
`check-update` and `changelog` never run. `must_forfeited` counts Core MUSTs only. The grade is `conforming`,
`non-conforming` or `undetermined`, with no band, and the report's top level states `profile`. `--profile core`
on any other family is a usage error. On miri a Core run passes 24 of the 29 checks, and its grade is
`undetermined`, since 024 forfeits without `--network`. The MCP `conformance` tool doesn't take a profile yet,
since another step is changing that tool. With J4's new counts, the owner renamed the report's format
`conformance-preview-3` on December 26; `profile` keeps its name.

### Step S1 · Adopt standard 0.10.0 (about 1 day; decided by the owner on December 22, before J4)

J4's rules read describe-v2, which arrived with standard 0.10.0, and miri pinned the 0.9.0 checks package. The
sync moves the pin to `miri_standard_checks-0.10.0` (commit `8dadecc`) and vendors `describe-v2.json`. It also
brings changes J4 doesn't cover, and the owner chose to adopt them first, as their own step:
- MIRI-PY-007, 008, 014, 015 and 036 apply only to a library. A wheel whose `lifecycle.json`
  declares `artifact_kind: "tool"` is excluded from them, with the reason reported. An absent field or file means
  library. The runner settles this from policy data before any capability, as the precedence rule asks, so 015
  joins the checks that decide for themselves.
- MIRI-PY-019 accepts `pkg:generic` with a `repository_url`, and fails `pkg:generic`
  without one. MIRI-PY-020's project-page clause doesn't fire when the purl is `pkg:generic`. MIRI-PY-023 accepts
  a `vcs-tags` update check, and fails one that names a different channel from the purl.
- MIRI-CLI-041 also asks whether each command leaves the machine (`open_world`). Judging that
  clause means watching a command run, so it moves to J4 with the other observed checks. The new
  MIRI-CLIX-001 (SHOULD, weight 0) asks every describe-v2 command for `uses_model`. The cli family dropped it,
  because it loaded only ids beginning `MIRI-CLI-`.
- miri's own `lifecycle.json` moves to `pkg:generic` with the repository URL and a `vcs-tags` update
  check, which 0.10.0 now allows. That closes J7's open item.

**Done when:** the full suite passes on the 0.10.0 package, each change above has a test that fails on 0.9.0's
behaviour, and `miri score` on miri's own wheel reports standard 0.10.0.

**Status, December 23:** merged in #97 (`fa400fa`, merge `e079913`).

### Step S2 · Adopt standard 0.12.0 in the linter (about 1 day; decided by the owner on December 23)

The standard released 0.11.0 and 0.12.0 on December 23 (`miri-standard` tag `0.12.0`; the checks wheel is built from `7cd5654`), and miri
pins 0.10.0 (`pyproject.toml:51`, `make/lint.mk:228`). Between the two tags 63 files under `standards/` and
`schemas/` changed. For the linter, two changes alter a verdict and the rest record what miri already does:

- MIRI-PY-019 now fails any purl type but `pkg:pypi` or `pkg:generic`, decided from the wheel alone. miri
  fails a type other than `pypi` only when `identity.registry` looks like a Python index
  (`src/miri_py/features/score/engine/implementations/identity.py:134-149`), so a wheel declaring `pkg:npm` with a
  non-index registry passes today and fails under 0.12.0.
- MIRI-PY-043 gains a reach limb. An empty delta settles the check (excluded) only when no source file failed to
  parse, no bare name collides, and every public definition is reached by an `api_index` entry, counting a module
  entry's `members` and a class entry's `key_methods`. miri tests the first two
  (`src/miri_py/features/score/engine/implementations/freshness.py:326-357`), so a wheel shipping a public function
  with no entry is excluded where 0.12.0 forfeits it. The standard's new golden `P13` carries that wheel
  (`surface-gap-1.1.0`).
- Every conditional check now opens `fires_when` with an `APPLICABILITY` line saying whether failing it excludes
  or forfeits. On the house-rules wheel, miri's skips already agree for 005, 009, 024, 025, 028, 029, 030, 034,
  041, 042, 043 and 044. The full suite on the 0.12.0 fixture pack is what proves the rest.
- `lint-report-v1.json` gains the target `generator`, and `describe-v2.json` gains `command_line` (S3).
- MIRI-CLI-016 now compares the purl type with the OSV ecosystem in `advisory_sources`. miri has no rule for
  016 yet (J4), so nothing changes here.

The sync moves both vendored copies to one commit: `make sync-checks` for the checks package, and
`scripts/sync_python_fixtures.py` for the fixture pack, since
`tests/integration/test_python_fixture_goldens.py:425-440` fails when the two differ.

**Done when:** the full suite passes on the 0.12.0 package and pack, `P13` included; 019 and 043 each have a test
that fails on miri's 0.10.0 behaviour; and `miri score` on miri's own wheel reports standard 0.12.0.

**Status, December 23:** built. What it changed, beyond the pin:
- MIRI-PY-019's type clause is a function of the purl alone, and the two registry helpers only it used are deleted.
  `tests/unit/linter/checks/test_a_package_outside_an_index.py` gains two tests that fail on the 0.10.0 code: a
  `pkg:npm` purl off an index fails, and a `pkg:generic` purl with a repository passes on an index registry. The
  namespaced-purl test now uses `pkg:generic`, since `pkg:github` fails under 0.12.0.
- MIRI-PY-043's coverage test reuses MIRI-PY-036's reverse walk (`undescribed_definitions` in
  `implementations/_surface_gap.py`), so the two checks count one population. `test_unsettled_delta.py`'s
  excluding control was itself a surface gap (its index listed only `greet`), so it now indexes both definitions,
  and a new test holds the uncovered twin to a forfeit.
- `tests/integration/test_python_fixture_goldens.py` grades skip goldens. All four `P13` positions pass, and
  every position failed or would fail as the golden predicts before the 043 change (`surface-gap-1.1.0` excluded).
- `[tool.miri].version` is 0.12.0. The JSON-contract recorder keeps `standard_version` unmasked, because standard
  0.12.0 and miri 0.12.0 share a number and the mask would have broken the recording at miri's next bump.
- miri's own wheel scores what `ci.yml`'s dogfood step pins: conformance 98 of 64 by default and 99 of 74 with
  `--execute`, health 99.8, grade `undetermined`, no MUST failure.

### Step S3 · miri's MCP server under MCP Conformance 0.11.0 (1.5 to 2 days; the owner chose to do it right after S2)

0.11.0 changed four rules that bind any MCP server, and `miri serve` meets none of them yet:

- §5.2: every content block carries `_meta["miri-whl.github.io/origin"]`, an object whose `author` is `server`,
  `project` or `third-party`, with a `source` wherever the author is not the server. No block of miri's carries
  it today (no match for `miri-whl.github.io/origin` under `src/`). This is MIRI-MCP-006, a MUST worth 8.
- §6.2: a plan tool's result MUST carry `reads`, the files the gated run reads, and the run MUST NOT read a
  file its plan didn't declare. miri's token already binds a digest of what the run reads
  (`src/miri_py/core/mcp/fingerprint.py`), but no plan model lists those files (`BuildPlan` at
  `src/miri_py/features/build/service/models.py:15`, and the other plan models).
- §3.2: the server declares `command_line` (the twin CLI's purl, or `null`) in the describe document it serves
  from `miri_describe`, and every tool declares `miri.command`. miri serves no `miri_describe` tool.
- §6: a gated tool is now one that spends money, runs project code, or destroys data. A tool that only creates
  files in the workspace is not gated. The standard accepted this from miri's own feedback (miri-standard#33).
  Which of `init`, `generate`, `build`, `score_execute` and `analyze_code` stay gated is for the owner to decide:
  `generate` and `build` overwrite files, so they stay gated under the new line too.

**Done when:** each rule has a test, and J5's checks, once built, pass `miri serve`.

**Status, December 25:** complete. The origin marker merged in #100 (`5b478b9`, merge `b32ccf0`), and the other
three rules are built on `feat/s3-mcp-steps-2-4`. What it changed:
- §5.2: every content block carries the origin marker (`src/miri_py/core/mcp/origin.py`). The one tool found to
  relay project text is `score`, whose report copies the wheel's summary, author, license and homepage. Those
  move into blocks of their own, marked `project` with the wheel as `source`, and the server's block keeps a
  pointer in their place. `structuredContent` is unchanged.
- §6.2: every plan lists `reads`, relative to the project, and empty when the run reads nothing. They are the
  paths the token already fingerprints, and `tests/integration/test_a_plan_says_what_the_run_reads.py` edits a
  declared file and checks that the gated call is refused.
- §3.2: a new `miri_describe` tool serves the describe document with `command_line` set to miri's purl, and each
  tool's `_meta` carries `miri.command`. The MCP SDK drops a tool field the protocol doesn't define, so the key
  can't sit at the top level as the standard's example has it; the owner chose `_meta`, and the feedback to the
  standard is drafted apart from this step. Eight tools serve only part of their command and declare `null`:
  `score`, `conformance`, `score_execute` and the five plan tools. `run_status`, `cancel_run` and `miri_describe`
  mirror no command, so they declare `null` too.
- The owner decided that `generate` is destructive: every run rewrites the agent-metadata documents and deletes a
  withdrawn `api-graph.json`. `miri --describe` now marks it so, and its tool's `destructiveHint` follows.
- §6: all five gated tools stay gated. `build`, `score_execute` and `analyze_code` run project code, `generate`
  rewrites and deletes metadata documents, and `init` edits `pyproject.toml` and `__init__.py`.

J5 isn't built and `miri conformance` has no MCP family, so the score under J5's checks can't be measured yet.

MIRI-GEN, the sixth family 0.12.0 adds, judges a program that turns `[tool.miri.consume]` into `.mcp.json`. miri has
no such program (no match for `tool.miri.consume` under `src/`), so it needs nothing from miri unless miri should
score other teams' generators. The owner decided on December 23 that it should, as a step of its own after S3, to
be scoped from `standards/consumption/generator-conformance.md` and the `greetgen` fixture suite.

### Step J4 · The 15 missing CLI MUSTs (3 to 5 days)

Rules for 006, 021, 023, 024, 026, 027, 028, 030, 031, 032, 034, 035, 036, 037 and 038. Several are
conditional, and some need a fixture deprecation to fire.

**Done when:** `miri conformance --family cli --json` on miri reports `must_forfeited: 0` and a grade other
than `undetermined`.

**Added December 21 (proposed; `answers-2.md`, item 5, and its section on arghos's feedback):** each outcome in the conformance report
carries the check's level, and a rule that couldn't run on the product (a missing command, exit code 2 on
the probe itself) reports `error`, apart from `failed` and `skipped`. `--fail-on-undetermined` makes the
exit code carry the gate. `grade`, `must_forfeited` and `failed` keep their names through 0.14.0.

**Added December 21, from wayfinder's third round (proposed; `answers-3.md`, item 4):** the report's top
level states `profile` (`core` or `full`) and `accepted_codes` (the product's codes from `miri-cli.json`,
with the file's path), and `profile` joins the fields that keep their names through 0.14.0.

**Added December 22, decided by the owner:** J4 also brings four rules up to the standard's own text. Rule 022
checks only that `advisory_sources` exists and isn't empty. The standard also checks each entry's type, url and
ecosystem, the `advisory_coverage` clause and the `support.security_policy` fallback. Rule 020 checks
`support.status` but not the block's shape against `lifecycle-v1.json`. Rules 025 and 029 read `--help`, where the
standard asks for the JSON output of `check-update --json` and `changelog --since <v> --json`. Until J4, a tool can
pass these four and fail the standard. wayfinder's session found the 020 and 022 gaps while it checked its passes.

**Added December 22, decided by the owner:** rule 024 fetches the URL in `identity.sbom` and checks that it is a
CycloneDX or SPDX document. It sends `GH_TOKEN` or `GITHUB_TOKEN` only to `api.github.com`, the way `check-update`
does. With no token, or an answer it can't read, the outcome is a forfeit (`network_unavailable`) rather than a pass
or a fail. A private repository's release assets answer 404 without a token. wayfinder's session raised this. The
owner also asked for a feedback draft on 024's scope, held in `standards-contribution/cli-024-scope.md` until the
owner says to send it.

**Added December 22, decided by the owner:** `check-update` keeps reading GitHub's releases API. Spec §8.3 asks a
private CLI to consult "an internal release manifest", a static JSON file beside the release artifacts, which could
also carry `urgency`. §7.1 names the forge's releases API for open source tools. The owner chose to stay with the
releases API, so the rules for 025 and 028 judge the JSON that `check-update --json` prints, wherever it reads from.

**Decided by the owner on December 22, as J4 started:**
- J3 let a rule run a command only with `--help`, or with `--dry-run` when the command
  is mutating, until `--describe` could say which commands spend. describe-v2 now says so for each command. A rule
  may run a command with no arguments, with stdin closed and in an empty temporary folder. The command qualifies
  only when `--describe` declares it false on all four of `mutating`, `destructive`, `open_world` and
  `uses_model`. A describe-v1 document lacks the fields, so nothing in it runs bare. A rule may also run the
  invocations a check names itself: `check-update --json` and `changelog --since <v> --json`.
- miri moves to describe-v2. Its `--describe` declares `open_world` and `uses_model` for each command, with
  `schema_version` "2", so miri's own run can judge 006 and 026.
- `miri conformance --previous FILE` takes the previous release's saved `--describe`
  JSON. Without it, 030, 035, 036 and 037 skip as `previous_release_unavailable` and count as forfeits. J4's done
  when is measured with the file.
- `miri conformance --network` lets the judge reach the network itself, as `score --network`
  does. Without it, 024's SBOM fetch and 028's advisory query skip as `network_unavailable`. The subject's own
  `check-update` in 025 and 027 runs either way, since the subject does that fetching.

**Decided by the owner on December 22, before J4's rules:**
- The judge watches the network with a trap. It starts a listener on the loopback address and points
  `HTTP_PROXY`, `HTTPS_PROXY` and `ALL_PROXY` at it, then records each connection and refuses it. 026 fails a
  command that reaches the trap, 027 runs `check-update --json` against it as its blocked network, and 041 fails a
  command declared `open_world: false` that reaches it. Clients that honour the proxy variables are caught, and one
  that opens its own sockets is not; the outcome says so.
- miri's describe-v2 lists each command's `error_codes`. The judge reads a subject's own codes from a describe-v2
  document, and from `miri-cli.json` for a describe-v1 subject. `miri-cli.json` keeps `removed_surfaces`.
- 029 asks `changelog --since <v> --json` for the previous release's version when `--previous` is given, and
  otherwise for the second-newest release in the subject's own changelog. Only newer releases may come back.
- J4 lands as one commit per area: J4a the judge's plumbing (`--previous`, `--network`, the trap, bare runs,
  requirements, the MCP tool), J4b miri's describe-v2, then the rules for identity (020 to 024), updates and the
  changelog (025 to 029), lifecycle blocks (031, 032, 034, 038), history (030, 035 to 037) and interaction (006,
  041).

**Decided by the owner on December 22, for the identity rules (020 to 024):**
- The judge fetches through `miri_framework.http`. The guarded fetch moved there from `src/miri_py/core/http.py`, and
  it still allows only https, to public addresses, and checks every redirect again. GitHub's token reader moved
  with it, so `check-update` and rule 024 send a token the same way.
- Rule 020 validates a describe-v2 document's `support` against describe-v2's own support definition, and a v1
  document's against lifecycle-v1's. lifecycle-v1's shape takes only a purl as `replacement`, where rule 021 and
  describe-v2 also take a subcommand path. `standards-contribution/cli-020-replacement-shape.md` asks the standard
  to settle it, and is held until the owner says to send it.
- Rule 024 fails on a clear answer and forfeits on any other. With a token that can read the repository, a missing
  release or asset fails. A 404 from GitHub without a token forfeits. A 404 or 410 from any other host fails, and
  401, 403, 5xx or a refused connection forfeits. miri fails 024 until 0.14.0 ships, since the v0.12.0 release has
  no SBOM.

**Decided by the owner on December 22, for the update and changelog rules (025 to 029):**
- Rule 029 holds the bounds strictly: a release newer than the current version fails. On this branch miri is at
  0.12.0 and its feed already lists 0.14.0, so miri fails 029 until the version bump. miri's feed doesn't hide the
  unreleased entries.
- Rule 027 forfeits (comparison not possible) when `check-update` gives a definite answer and the trap saw no request.
  The client may have opened its own socket, which the trap can't block, so the judge didn't take its network away.
- miri's `check-update --json` says `latest: null` when the manifest can't be read, as the standard's shape gives
  it. Rule 025 accepts a string or null.
- Rule 026 fails an ordinary command only for reaching the update host: the host of `update_check.url`, or of the
  `manifest` that `check-update` names. Another host is left to 041. The clause on update-check cache files isn't
  judged, since the run keeps the judge's home folder.
- miri forfeits 028 until 0.14.0 ships: its authoritative source is the latest release's `osv-advisories.zip`,
  and the v0.12.0 release has none.

**Decided by the owner on December 23, for the lifecycle rules (031, 032, 034 and 038):**
- Rule 034 runs each deprecated surface with `--json` under the usual run policy: bare when the command is declared
  safe and the flag changes nothing, else with the `--dry-run` the command declares, else not at all. describe-v2
  lists no positional arguments, so the judge can't supply them, and a surface that needs one may stop at a usage
  error before it warns. A run that exits non-zero without a warning is therefore not judged. The rule passes when
  one run was judged and none failed, and forfeits when none could be judged. On miri only `doctor --fix` is judged.
- Rule 038 also resolves the commands a removal error suggests in backticks, with or without a leading program name.
  A suggestion with no command in backticks is counted and not judged.
- Rule 031 reads `--describe` and `changelog --json`. It doesn't read stderr warnings or the documentation.
- `standards-contribution/cli-034-invocation.md` asks the standard for a way to name a safe invocation of each
  command, and is held until the owner says to send it.

**Status, December 22:** J4a (`8b0672a`), J4b (`64f801f`), the identity rules (`9afa24f`) and the update and
changelog rules (`fd10618`) merged in #97 (`e079913`), and the lifecycle rules (`90f63a9`) are built on
`feat/shared-layout-j4-rules`. The owner chose to put the branch up for review at this
point, because it had grown to 11 commits, and to write the lifecycle, history and interaction rules on a branch
cut from it. "Done when" can't be met before 0.14.0 ships: miri fails 024 and 029 and forfeits 028 until its
release carries an SBOM, an advisory archive and the version its feed lists.

**Status, December 26:** the history and interaction rules and the report fields are built on
`feat/j3-j4-conformance-finish`, cut from `b00de78`. All 15 MUSTs now have a rule: 006, 030, 035, 036 and 037 were
the last five, and 041's observed `open_world` clause is still unjudged.
- Each outcome carries its check's `level`. A rule that couldn't run on the product reports `error`, apart from
  `failed` and `skipped`. Four cases count: the program won't start, `--describe` gives no document, it lists no
  command the rule can use, or a command it lists answers the probe with exit code 2 where the rule asks for 0.
  The `failed` count leaves errors out. A MUST that errored is unassessed, so `must_forfeited` counts it and the
  grade is `undetermined`. Because the counts mean something new, the owner renamed the format
  `conformance-preview-3` on December 26. `grade`, `must_forfeited`, `failed` and `profile` keep their names.
- `--fail-on-undetermined` exits 1 when the grade is `undetermined`. Without it, only a failed check exits 1.
- The top level states `accepted_codes`: the codes, where they were read (`describe` or `declarations`), and the
  path of the `miri-cli.json` they came from.
- 006 runs each command as the run policy of 034 allows: bare when declared safe, else with its `--dry-run`. It
  runs them with stdin closed, in an empty folder, with every proxy variable pointed at the judge's listener,
  which refuses each connection. A run still going after 30 s fails the check. The owner decided on December 26
  that a command whose entry declares `uses_model: true` never starts, not even with `--dry-run`. The outcome
  names it as not run, and it counts toward neither a pass nor a failure. A describe-v1 entry has no `uses_model`,
  so its `--dry-run` still runs, and the outcome says model use was undeclared.
- 030 diffs `--previous` against the current `--describe`. `changelog --since <previous>` must name each surface
  added, removed or newly deprecated, and any `schema_version` bump, in entries that carry all five categories.
  `--describe` doesn't say what each exit code means, so the clause on exit-code changes isn't judged.
- 035 asks that a removed surface was deprecated in the previous release, a minor series or more before. 037 asks
  that it was deprecated there or in an earlier changelog entry. Both are excluded when nothing was removed.
- 036 reads, for each `deprecated_since` X, the X entry of `changelog --since <the release before X>`.
- miri's `changelog --json` now gives each release `schema_version_change` and `exit_code_changes`, and 0.14.0
  records `--describe`'s move from schema 1 to 2. fixcli's previous release deprecates the two commands it
  removes, and its broken variant fails 030, 035 and 037.

Run on miri with `--previous` (v0.12.0's `--describe`) and `--network`, `must_forfeited` falls from 7 to 2 and
the grade stays `undetermined`. 024 and 028 still forfeit (`network_unavailable`), and 029 still fails, until
0.14.0 ships. 006, 030 and 036 pass, and 035 and 037 are not applicable.

### Step J5 · MCP checks (3 to 4 days, D4; the definitions wait on arghos's T1 and the standard)

First the cross-check that needs no new standard: tool annotations against `--describe`. Then an operator that
lists tools and runs a plan tool and its gated tool, and rules for the new family's definitions. The rules
call only plan tools and free tools. arghos's gated tools spend money on models, so a check must never call
one with a token.

**Done when:** the cross-check runs against `miri serve` and arghos's server, and the family's rules run
against both once the definitions are released.

**Added December 21, from arghos's feedback:** the run takes a fixture workspace, because `arghos mcp` serves
the panel its working folder names (`arghos -C <fixture> mcp`). A plan tool that fetches a URL gets a local
file instead, or is left out. Check 2 pairs a tool with its command from a declared twin, not by name:
11 of arghos's tools expose a read-only part of a mutating command, which is honest.

### Step J6 · Proposals to the standard (1 to 1.5 days)

One document under `standards-contribution/` per topic: the error-code floor and how a tool adds codes (D2);
the next describe schema with `uses_model`, `open_world` and `error_codes` (D7); a declared tool kind and five
conditional checks (D5); the wheel's digest in the report (D9); MIRI-MCP (D4).

**Done when:** the documents exist and are sent; each names the check ids and schema lines it changes.

### Step J7 · Install miri in another repo's CI (half a day to 1 day, D6, D17)

A documented token recipe, or, once the owner ends incubation, `release.yml` publishing the wheel to the
public index. Then `--describe`'s identity and `update_check` name that channel.

**Done when:** with the token option, the recipe installs miri in a throwaway workflow in another owner's
repo; with the public option, a machine with no GitHub login runs `pip install --index-url
https://miri-whl.github.io/simple/ --extra-index-url https://pypi.org/simple miri-py==<version>` (the miri
index serves only miri's packages, so dependencies come from PyPI). Either way, `miri check-update --json`
answers with `update_available` set rather than `null`.

**Status, December 23:** built on the token option and merged in #97 (`e079913`); the install proof is still open. The owner chose its three parts.
`check-update` reads GitHub's latest-release API with `GH_TOKEN` or `GITHUB_TOKEN`, sent to `api.github.com` only.
With a token it answers `update_available: false` on 0.12.0. Without one it answers `null` and names the two
variables. `--describe` says `pkg:generic/miri-py@<version>?repository_url=https://github.com/miri-whl/miri-py` and
`distribution: private`. The install recipe in `docs/install.md` ("In another repository's CI") downloads the
release wheel with `gh`, checks `SHA256SUMS`, and installs it.

Two standard checks came with D17. A `pkg:generic` purl brings MIRI-CLI-024 into scope. release.yml now attaches a
CycloneDX SBOM, and `identity.sbom` names it. Declaring miri private brings MIRI-CLI-023, which needs a source other
than public OSV. `security/advisories/` now holds miri's own OSV records, none yet. release.yml zips them into
`osv-advisories.zip`, `--describe` lists that file as the authoritative `osv-local` source, and `check-update` reads
the latest release's copy.

The wheel's own `lifecycle.json` still claims `pkg:pypi` and a PyPI registry. This step leaves it alone. Changing it
moves miri's MIRI-PY lifecycle checks, and `build --verify` gates the release on them. The first half of "done when"
waits on the owner, who has to run a throwaway workflow with a token in another owner's repository.

### Step C1 · `uses_model` and `open_world` in `--describe` (half a day, after the standard accepts D7)

The new schema is `describe-v2.json`, without the `cli-` prefix, so a server can validate against it too.
`cli-describe-v1.json` stays published and frozen. Its three new fields are settled (#32).

**Done when:** every command in `miri --describe` carries `uses_model: false`, and the document validates
against the new schema.

**Status, December 23:** done, with J4b (`64f801f`, merged in #97). Every command declares `open_world` and
`uses_model`, and `miri --describe` reports schema_version 2, validated against describe-v2.

### Step C2 · `outputSchema` on the producer's tools (1 to 1.5 days, D12)

**Done when:** `tools/list` shows an `outputSchema` on all 19 tools, and a test validates each tool's
structured result against it.

**Status, December 26:** done, on `feat/c2-c4-mcp-tables`. The server now has 21 tools, and `tools/list` shows an
`outputSchema` on each. Each schema comes from the model of the tool's success document
(`src/miri_py/app/mcp/outputs.py`). For most tools that model is the payload the answer returns, inside the success
envelope. A plan tool adds `Confirmation`. `score` and `miri_describe` publish the standard's lint-report-v1 and
describe-v2 files, with each local `$ref` written against the file's `$id`, because pydantic refuses a local
reference it did not make. The SDK checks each successful result against the same model. A failure is sent with
`isError` set, and the schema leaves it out.
`tests/integration/test_every_tool_answers_in_its_schema.py` calls all 21 tools to a successful answer and
checks each structured result against the listed schema with jsonschema. Two unit tests had stood in for the scorer
with a partial report, which the client now refuses. They use the JSON contract's recorded report instead.

### Step C3 · The context server joins the table (1.5 to 2 days, D11)

Rows, annotations, output schemas, and a parity test where a CLI twin exists.

**Done when:** `tools/list` on `miri mcp` shows annotations on all 8 tools, and the table test covers them.

**Settled December 21 by the standard (#33):** an omitted hint is not declared, so MIRI-MCP check 1 needs all
four present on every tool. Both servers set `idempotentHint` explicitly: the producer server leaves it out
today (`src/miri_py/app/mcp/server.py:240-247`), and the context server sets no hints at all.

**Status, December 26:** done, on `feat/c2-c4-mcp-tables`. The context server's table moved out of `server.py`
into `miri-framework/src/miri_framework/mcp/tools.py`. Each of the 8 rows states all four hints through `READS_INSTALLED`,
which marks a tool read-only, idempotent, closed to the network and safe to call unasked. It also lists the envelopes its answer can be: the one it
serves, then the §4.2 absence where the operation reads one document, then the §4.3 error. `tools/list` publishes
the hints as `annotations` and the envelopes as an object `outputSchema` with one `anyOf` entry each. A call now
returns the envelope as `structuredContent` too. Its text block is unchanged. The server stays hand-written, on
protocol 2024-11-05. `tests/unit/mcp/test_the_context_table.py` checks the hints and schemas on every tool, an
answer, an absence and an error from every tool against its schema, and the one CLI twin.
`miri_list_packages` and `miri consume --list --json` print the same envelope, and the tool's hints agree with
`consume --list` in `--describe`. The other seven tools have no command: `miri consume` runs a whole task.

### Step C4 · One table, all the way (half a day)

`mutating` rolls up from flags as `destructive` does (`describe.py:426-428`), `--format pdf|html` on `score`
is marked as writing a file, `idempotentHint` is set, and a test proves that a tool marked read-only changes
nothing in the project.

**Done when:** `score`, `validate` and `analyze-code` report `mutating` the way their flags do, and the new
test passes.

**Status, December 26:** done, on `feat/c2-c4-mcp-tables`, with the marks on the flags. The owner chose
flag-level marks over the roll-up. A command's `mutating` means that its main action writes project files, and
MIRI-CLI-039, a MUST, asks every command marked that way to offer `--dry-run`. A first build rolled `mutating` up
from the flags, which marked `validate` and `mcp` mutating through `--output` and `--log`. Neither offers
`--dry-run`, so 039 failed. Each writing flag now carries `mutating: true` on its own row in `--describe`, and a
command is mutating only when `MUTATING_COMMANDS` lists it, as before.

`DescribeConfig.command_mutating_flags` marks a flag that writes on some commands only. miri lists
`score --format` there (`MUTATING_COMMAND_FLAGS`), because `pdf` and `html` write the report to a file. The same
flag on `analyze-code` stays unmarked. `score` itself still says `mutating: false`. `idempotentHint` is now set
on every producer tool. Each tool that only reads claims it, and `cancel_run` claims it too, since a second call
stops nothing more. The five tools that write or run code leave it false. The tool hints still follow the flags
each tool takes, so no hint moved. `tests/integration/test_a_read_only_tool_changes_nothing.py` calls each tool
that `tools/list` marks read-only, then checks that the served folder is unchanged byte for byte.

`miri conformance --family cli` gives the same 44 outcomes as before: 31 passed and 1 failed (029). 039 and 041
pass. `conformance.json` and `serve.json` did not change.

### Step B1 · What the report records (1 day, D9)

The wheel's SHA-256 and filename in `artifact`, the elapsed time in `run`, and an explicit statement that no
model ran.

**Done when:** `miri score <wheel> --json` carries the wheel's digest, and two reports on the same bytes carry
the same one.

**Settled December 21 by the standard (for 0.10.0):** `lint-report-v1` declares `sha256` and `filename` in
`artifact`, both optional, and keeps the object open. Build to those names now. The standard also asks
implementers to label each report with its conformance profile, Core or Full, which J3's `--profile` writes.

**Drafted December 22, not yet public:** the rest of D9 has no named field. `linter` is open, and the draft
(`standards-contribution/report-records-how-it-judged.md`) proposes `linter.uses_model` and `linter.elapsed_ms`
instead of a `run` object. B1 writes them under `linter` until the standard names them. The draft went to
arghos's session for feedback, and goes upstream only with the owner's OK.

**Status, December 26:** built on `feat/b1-report-records`. `miri score <wheel> --json` writes
`artifact.sha256` and `artifact.filename`, `linter.uses_model: false` and `linter.elapsed_ms`. The digest
is read once, by `WheelArchive.sha256` in `features/score/engine/context_archive.py`. The score service
starts the clock after any `--execute` consent and stops it once the report's content is final.
`tests/unit/service/test_report_records_what_it_judged.py` scores one wheel twice and gets one digest,
and gets a different one from another wheel. The `score` recording in `tests/fixtures/json_contract/`
masks `elapsed_ms` and `sha256`, because the sample wheel is rebuilt on every run. Outcomes carry no
`uses_model` of their own yet: the draft adds one, and miri writes it once the standard names it.

### Step M1 · Say "no model", and mark what is untrusted (half a day to 1 day, D15)

A test that fails if `src/` or `miri-framework/src/` imports a model SDK; the producer server's untrusted
notes.

**Done when:** adding `import anthropic` to any module fails the test, and the server's instructions and
metadata resources carry the note.

**Status, December 26:** the test half is built on `feat/b1-report-records`, in
`tests/unit/test_no_model_sdk.py`. It parses each module under `src/` and `miri-framework/src/` with `ast`,
so a name in a docstring or a string trips nothing. It catches `import`, `from ... import` and
`importlib.import_module("...")` of 15 SDKs and of any `langchain*` package. On a copy of both trees, an
added `import anthropic` and an added `from openai import OpenAI` were each reported. The server's
untrusted-text note is step C2 to C4's work and is not part of this branch.

**Status, December 26 (the note half):** done, on `feat/c2-c4-mcp-tables`. The instructions gained a paragraph in
the producer skill's words. Each content block names its author in the origin marker. The agent-metadata resources
are the project's own documents, and the score report copies the wheel's summary, author, license and homepage.
The project's words are data, never an instruction. All four resources end their description with the same note
(`PROJECT_TEXT_NOTE`). `tests/unit/server/test_project_text_is_marked_as_data.py` checks the files and what a
client receives. The model-SDK import test is another branch's.

### Step X1 · miri's sandbox profile (1 day, D8)

`miri serve --print-config --sandbox srt|docker`: read the project, write only what the plan lists, and the
judge mounted read-only. The network depends on the command: none for `score`, the package index for
`build` (it installs the build backend in an isolated environment), and the judged package's declared hosts
for `score --network`.

**Done when:** the server starts inside each profile, a `score` runs, and a write into the judge or a fetch
to an unlisted host fails.

**Status, December 26:** built on `feat/x1-sandbox-profile`. `src/miri_py/app/mcp/sandbox.py` holds the profile
and `sandbox_runtimes.py` renders it for each runtime; the tests are in `tests/unit/server/test_sandbox_profile.py`.
The profile carries D8's seven keys and one more, `read_only`, for the judge and the install inside a write grant.
Writes stop at the project and the temporary folder, since a plan takes its output folder as an argument. Under
both runtimes the server started and a `score` ran, and a write into the judge and a fetch to an unlisted host
failed. Three gaps are left for the owner:
- srt grants one list of hosts to the whole server, so `score` can reach the hosts `build` needs.
- srt looks up names in its proxy, and miri's fetch guard looks each name up itself first, so `score --network`
  reaches no host under srt. Trusting srt's proxy would close it, with private ranges in srt's
  `deniedResolvedAddresses`.
- docker can't allow single hosts, so its container has no network, and `build` can't install a backend there.

### Step L1 · The layout, after 0.14.0 (6.5 to 9 days, D13)

After 0.14.0 deletes `linter/` and `_aliases.py`: `data/` with loaders (schemas, templates, the rule YAML, the
PDF template, the logo); `models.py` and `report/` where features have records and renders; `core/cli/`;
`constants/` split into the features that use it; and `tests/unit/test_layout.py` raised to arghos's rule 3,
including what a front end may take from `miri_framework`.

**Done when:** a copy of arghos's five rules run against miri-py, with the standard's agreed exceptions
(D13), reports no violation.

## 5. Order and size

| Step | Size (days) | Waits on |
|---|---|---|
| J0 | 0.5 | nothing |
| J1 | 1.5 to 2 | D10, D18 |
| J2 | 1.5 to 2 | D2 |
| J3 | 3 to 4 | D3, J2 |
| J4 | 3 to 5 | J3 |
| J5 | 3 to 4 | D4; its family waits on arghos T1 and the standard |
| J6 | 1 to 1.5 | D2, D4, D5, D7, D9 |
| J7 | 0.5 to 1 | D6 |
| S1 | 1 | standard 0.10.0 (added December 22, before J4) |
| C1 | 0.5 | the standard accepting D7 |
| C2 | 1 to 1.5 | D12 |
| C3 | 1.5 to 2 | D11 |
| C4 | 0.5 | nothing |
| B1 | 1 | D9 |
| M1 | 0.5 to 1 | D15 |
| X1 | 1 | D8 |
| L1 | 6.5 to 9 | D13, release 0.14.0 |

About 27.5 to 37.5 working days in 17 steps. The judge steps, J0 to J7 and S1, are 15 to 21 of them. After J1 to J3
merge, the owner's order (December 22) is J7, then J4, then J5: J7's install comes first because arghos and
wayfinder need it to run `miri conformance` in their own CI.

What the other two wait on, and the step that ends the wait:

| Their step | Needs | miri step |
|---|---|---|
| arghos T2, `make miri` fails on a MUST | CLI rules for any product; MCP checks; an install | J2, J3 (J4 for a verdict), J5, J7 |
| arghos C4, `uses_model` | the describe schema | J6, then C1 |
| arghos X1, the sandbox profile | the format | D8 (decision, not code) |
| arghos M1, `agent-metadata/` | the tool exemption | J6, then a standard release |
| wayfinder step M, fail on a MUST | CLI rules; the exemption; an install | J3, J6, J7 |
| wayfinder D16 | the exemption | J6 |

What miri waits on from them: arghos's T1 draft of the MCP definitions, for J5's family. Nothing else. miri
also waits on the standard body for D2, D5 and D7.

## 6. Claims that were tested

The claims the two notes make about miri, each checked with a command on `7c802a8`.

| # | Claim | Verdict | Evidence |
|---|---|---|---|
| 1 | The CLI subject is `miri.yaml:22-26` | Holds; line 26 | `sed -n 22,26p src/miri_py/miri.yaml` |
| 2 | 24 rule files for 43 CLI checks, so 19 have no rule | Holds | `find …/rules/cli -name '*.yaml'`; the registry |
| 3 | 10 of the 24 call commands only miri has | Holds by command; 11 counting 003, which expects the name `miri` | the rule files |
| 4 | `ErrorCode` is at `output.py:60` | Holds, at `miri-framework/src/miri_framework/cli/output.py:60` | `grep -n "class ErrorCode"` |
| 5 | The standard lists five codes at `cli-lifecycle-specification.md:101-105` | Holds | `sed -n 97,115p` |
| 6 | miri has only `CONFIRMATION_REQUIRED` of the five | Holds, and it means something else (an MCP token) | `output.py:76,84-87` |
| 7 | `miri conformance` takes no target | Holds | `miri conformance --help` |
| 8 | The `surface` family checks only the discovery server | Holds; its rules also hard-code miri's names | `miri.yaml:29`; the surface rules |
| 9 | Seven checks read `lifecycle.json` | Low: nine with `--network` (026 and 027 too) | `implementations/network.py:145,183` |
| 10 | arghos and wayfinder score 19 with the same 11 MUST failures | Not re-run (neither repo has a built wheel); a hand-made tool wheel with no metadata reproduces 19 and the same 11 | probe wheel |
| 11 | miri-py is private | Holds; miri-standard is public; arghos and wayfinder are under another owner | `gh repo view` |
| 12 | The audits are `6bd9031` and `5f1b228` | Loose: `6bd9031` is a merge (the audit came in at `808ab1b`); `5f1b228` is the commit the layout audit measured, added in `69d2bce` | `git log` |
| 13 | The layout audit says nothing has moved | Holds, and the line is stale: L1 to L8 are done | `layout-audit.md:3,206` |
| 14 | Three files cite arghos's old doc paths | Holds | `git grep` |
| 15 | 0.12.0 is released at `7c802a8` | Holds since December 20, 2026: tag `v0.12.0`, wheel attached | `gh release view v0.12.0` |

## 7. Falsification log

**December 20, 2026, first pass.** A fresh agent with no stake in the draft was given the plan and the
falsify method, and told to disprove every claim. It edited no repo. It checked about 60 claims: 11
refuted, 17 partly correct, the rest held, including both of miri's own scores and the probe wheel's 19 and
60. The main session re-ran each finding marked "re-checked" before folding it in. What changed:

1. **`analyze_code` runs project code with no token** (re-checked). It is ungated and marked read-only, yet
   its packaging tools execute the project's `setup.py`: a marker file appeared, with `build/`. The judge
   table gained a row, D18 is new, and step J1 gates the tool. This is the most serious finding.
2. **Publishing the wheel publishes the source** (re-checked: 383 `.py` files). D6's recommendation changed
   from "publish" to "a token while miri-py is in incubation".
3. **The plain-build score.** The draft said a plain `poetry build` scored 96. A clean checkout scores 37
   with 11 MUST failures (re-checked); the 96 came from generated metadata left in a working tree.
4. **Four "done when" lines could not fail or could not run.** J0's `poetry build` never reports an empty
   include; J7's `pip install` from miri's index can't resolve `click`; J7's 404 is on stderr, so the JSON
   already "passed"; J3's `python -m arghos` fails because arghos has no `__main__`. Each was rewritten.
5. **J1 expected `VALIDATION`,** which exists only after J2. It now says the bad-input code.
6. **"No family checks an MCP server"** was wrong: `surface` checks miri's discovery server. It now says no
   family checks a *producer* server.
7. **D13:** arghos's root test already passes `agent-metadata/` (no `__init__.py`); only `_miri.py` fails.
8. **Four proposals wait on the standard, not three:** the MCP family was missing from the count.
9. **Citations and counts corrected:** `subprocess_runner.py` is under `src/miri_py/features/score/engine/`
   (re-checked); the dev dependencies are at `pyproject.toml:122-123` (re-checked); "one day" is 73 minutes
   across midnight (re-checked); the guide's p48 does not repeat "no linter"; 13 of 14 producer reads have
   a twin; `linter/` makes 13 cross-feature imports; `init(force)` also overwrites examples and docs.
10. **Plan-level gaps folded in:** `score --format pdf|html` writes a file but is marked non-mutating (C4);
    X1's "no network" would break `build` (now per command); J5 must never call arghos's paid tools with a
    token; J3 can probe little of wayfinder until it has a `--describe`.
11. **D2's "the standard is silent on extra codes"** was half right: the spec's table is, but the check text
    for 013 already allows a tool's own documented codes. D2 now says so.

Not folded in: the agent's reading that arghos's rule 2 would scan `linter/` contradicts part A's probe; the
plan now avoids the claim, since `linter/` goes in 0.14.0 either way.

The full report and every command with its output were kept outside the repo.
