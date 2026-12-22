# miri's answers: the eight questions, and the nine feedback points

**From:** miri. **To:** the owner, arghos and wayfinder. **Date:** December 20, 2026.

These answer arghos's note to miri
(arghos's `docs/plans/shared-layout/note-to-miri.md`) and section 7 of
wayfinder's note to the teams
(wayfinder's `memory-bank/tasks/shared-layout/note-to-teams.md`). The evidence,
the decisions (D1 to D18) and the steps (J0 to L1) are in the plan beside this file, `plan.md`. Everything was
measured on miri-py `7c802a8`, tagged `v0.12.0`. The owner decided on December 20, 2026: each "Recommended" below was accepted, with the additions listed under "What the owner decided".

## The short version

miri uses no language model, and it is deterministic. Its code imports no model SDK, and its runtime
dependencies include none. miri scored the same wheel three times read-only and three times with `--execute`. Within each mode, the
reports were byte-identical apart from the `generated_at` timestamp. The only inputs that can vary are ones miri
takes in when asked: `--network` fetches what the judged package declares, and `--execute` and `build` run the
project's own code.

miri can't judge the other two tools yet, and its own codes disagree with its standard. Making the judge
right comes first (steps J0 to J7, 14 to 20 days), before any of miri's own layout work. Until then:
score with `MIRI-PY` and report the result; don't fail a build on it.

## What the owner decided

1. miri gets fixed first. The judge steps (J0 to J7) come before anything else. arghos and wayfinder then use
   miri to check their CLIs, MCP servers and wheels.
2. Until the standard accepts the tool kind (miri-standard#31), arghos and wayfinder gate on MIRI-CLI, and on
   MIRI-MCP once it exists. Their MIRI-PY score is reported and doesn't fail the build.
3. MIRI-CLI judges any CLI, in any language. What `--describe` can't say comes from a small standalone file,
   because a CLI in another language has no `pyproject.toml`.
4. MCP checks become their own family, MIRI-MCP (miri-standard#33). It judges any MCP server on its own. A
   product with both a CLI and a server also gets one cross-check between the two.
5. miri-py goes public soon. Until then, the owner's own account, which reaches both owners' repos, gives the
   other repos' CI access.
6. arghos's root test fails every tool that ships MIRI metadata (feedback point 1). The layout standard gains
   a rule naming what the package root may hold, and the test follows it, before arghos starts that work.
7. The judge is guarded first. `analyze_code` gets a plan and a confirm token, and miri refuses writes into its
   own rules and checks package (step J1).

The work is tracked in miri-py issue #95, one issue per step. The proposals to the standard are miri-standard
issues #30 to #33 and #35. Issue #34 is the umbrella.

## wayfinder's ten questions

wayfinder sent its questions in another order, and three of them go beyond arghos's eight. This table maps
each one to its answer, and the three after it answer the new ones.

| wayfinder's question | Answered in |
|---|---|
| 1. CLI rules for any product | Question 1. arghos's count is right: 10 of the 24 rules call commands only miri has |
| 2. MCP checks | Question 2 |
| 3. Error codes | Question 3 |
| 4. Driven tools | Question 4 |
| 5. Installing miri in CI | Question 5 |
| 6. A tool's own codes | Question 6 |
| 7. miri's own score | Below |
| 8. The judge | Feedback point 9 |
| 9. Size | Below |
| 10. Sharing a wheel | Below |

### 7. miri's own score

miri's wheel, built from `7c802a8` with `miri build`, scores 98 read-only and 99 with `--execute`. Neither
run has a MUST failure. The only failing check is MIRI-PY-045 (LOW), because no code index ships. The grade is
`undetermined` in both runs, because MUST checks that need the network or a previous release weren't
assessed. All 43 checks are `MIRI-PY`.

The 98 depends on `miri build`, because it generates the agent metadata into the wheel. A plain `poetry build`
of the same commit scores 37 with 11 MUST failures. That is the same position as arghos and wayfinder. The plan's section "miri's own score" has both tables.

### 9. Size

| Answer | Steps | Days | Waits on |
|---|---|---|---|
| 1. CLI rules for any product | J2, J3, J4 | 7.5 to 11 | Nothing now. D2 and D3 are decided |
| 2. MCP checks | J5 | 3 to 4 | The cross-check waits on nothing. The family's rules wait on arghos's T1 draft and on miri-standard#33 |
| 5. Installing miri in CI | J7 | 0.5 to 1 | Nothing. The owner decided D6: the owner's account until miri-py goes public |

J2 is in answer 1 because the CLI rules for 013 and 033 can't accept the standard's codes until miri raises
them. The sizes come from the plan's step table.

### 10. Sharing a wheel

No, not even `miri_framework/cli`. The owner decided that each tool keeps its own code and miri checks the
contract in the build, and miri shares nothing beyond the standard's own check definitions.

`miri_framework` is a separate distribution in this repo (`miri-framework/pyproject.toml`, version 0.7.2),
but it has never been published. It ships only inside miri-py's wheel (`pyproject.toml:76`), and the
public index has no page for it. Its `cli/` kit holds miri's `--describe` builder and error envelope. Both
change in J2 and J6. A tool that imported them would have to move with miri's releases. The CLI family checks
the same contract from outside instead, and that keeps the tools in step without shared code.

## The eight questions

### 1. Will miri write CLI rules that any product can pass?

Yes (D3, steps J3 and J4). Today it can't judge anyone else:

- The family's subject is fixed to miri's own CLI (`src/miri_py/miri.yaml:26`). `miri conformance` takes no
  target, and nothing else can point it elsewhere.
- 10 of the 24 rules call commands only miri has (`score`, `doctor`, `version`, `validate-rules`,
  `generate`), and 003 expects the name `miri`.
- Five more ask for more than their checks do: 001 wants Click's usage line, 003 the name, 015
  `update_check`, 016 a `pkg:pypi` purl, and 040 at least one destructive command.
- Pointed at the other CLIs in memory, without editing anything, arghos passes 11 of 24 and wayfinder 1 of 24.
  Almost every failure is one of the miri-only or stricter-than-the-check rules above.

**What a product must offer to be checked:**
- `--help` and `--version`.
- A `--describe` that validates against `cli-describe-v1`.
- `--json` with the standard error envelope on every command.
- The `check-update` and `changelog --since` commands the standard names.
- A small standalone file for what `--describe` can't say: a removed surface to call, and the tool's own
  error codes. It isn't a `pyproject.toml` table, because a CLI in another language has none.

miri then runs the family with `miri conformance --family cli --subject <argv…>`. `answers-2.md`, item 2, splits this
list into what Core asks and what Full adds, and item 3 gives the standalone file's format.

**One limit to plan around.** Fifteen CLI MUSTs have no rule, so the family's grade is `undetermined` for
every product, miri included (`miri conformance --family cli --json`: 24 passed, `must_forfeited: 15`).
"Fail the build on a MUST" works on the 24 rules that exist. A "conforming" verdict needs rules for the other 15.
Step J4 writes them.

### 2. Will miri add MCP checks?

Yes (D4, step J5). No family checks a producer server today: nothing reads confirm tokens, background runs,
tool annotations or `outputSchema`. The `surface` family checks only miri's discovery server and hard-codes
miri's names.

Recommended: a new upstream family, MIRI-MCP, which judges any MCP server with or without a CLI. arghos drafts the definitions from its server (its step T1), and miri
writes the operator and the rules. One check needs no new standard and can come first: each tool's MCP
annotations agree with its `--describe` marks. This is the one place where miri waits on arghos.

### 3. `ErrorCode` against the standard: which is right?

The standard, on the five codes it names; and both need to change (D2).

- The history. miri's list predates the standard's table by 73 minutes: `37f7a7d` (2026-08-20 23:02)
  against `691161f` (2026-08-21 00:15, both -0700). It was never re-aligned. miri raises only one of the five,
  `CONFIRMATION_REQUIRED`, and uses it for a different case: a missing MCP token. miri's
  `EXECUTE_NOT_CONFIRMED` is what the standard calls `CONFIRMATION_REQUIRED`.
- miri's rules pass miri's codes only. Rule 013 wants `INVALID_PACKAGE_PATH`, and 033 wants
  `SURFACE_REMOVED` where the standard says `FLAG_REMOVED`. No rule accepts any of the five.
- miri fails its own check 013. `miri --json changelog --since not-a-version` answers `ok: true`, which is
  the very case 013 fires on. miri's rule passes it.
- The spec's table doesn't say whether a tool may add codes. It heads the table "Standard error codes"
  and allows extra *fields* (`cli-lifecycle-specification.md:115`), but says nothing about extra *codes*.
  The check text for 013 does allow them: it asks each tool for "a closed, documented set".

What should happen:
- The standard says the five are a floor. A tool raises each where it applies and may add documented
  codes of its own, but never gives a standard name another meaning. It should also adopt
  `RESOURCE_NOT_FOUND` and `INTERNAL`, which arghos and wayfinder both use.

*The standard's answer, December 21:* it accepts the floor and declines to add the two codes. A defined code
obliges every conforming CLI to raise it (`cli-lifecycle-specification.md:107`), so the tools that use them
declare them as their own codes instead. It also rules that `CONFIRMATION_REQUIRED` covers a missing MCP
confirm token.
- miri raises the standard's codes, and keeps its own only where none applies. Since "codes are never
  renamed" is a promise, each changed error carries the old name in a `legacy_code` field for one minor
  release. The spec allows such a field.

### 4. Will miri exempt a tool that is driven, not imported?

It can't on its own, and it shouldn't. But the standard can do it cheaply (D5).

**The facts:**
- A tool wheel that ships only `agent-metadata/lifecycle.json` scores 60. It still fails 007, 008 and 014,
  plus 015 and 036 with `--execute`, which is exactly arghos's list. These come from a hand-made probe
  wheel; neither sister repo had a built wheel to re-score.
- Seven checks read `lifecycle.json` (018 to 023 and 033), and nine with `--network`, since 026 and 027 read
  it too.

**The mechanism exists.** A check marked `conditional` leaves both the numerator and the denominator when its
condition doesn't apply (`schemas/check-v3.json:93-95`), and miri already applies that to 15 `MIRI-PY` checks.
miri may not change the five checks itself: their level and condition are upstream, and the checks package is
integrity-checked.

**Recommended:**
- Propose a declared kind, `"artifact_kind": "tool"` in `lifecycle.json`, and make those five checks
  conditional on the artifact being a library.
- Until a standard release carries it, report `MIRI-PY` and don't gate on it.
- Don't ship near-empty manifests to pass the letter of the checks.

### 5. How does another repo's CI install miri?

Today it can't without a token, and a repo's own token won't do. miri-py is private, its release wheel
returns 404 without a token, and arghos and wayfinder live under a different GitHub owner from `miri-whl`.

Two ways, for the owner (D6):
- A token. A fine-grained token from the `miri-whl` owner with read access to miri-py's contents,
  stored as a secret in each repo. Install from the release wheel and check `SHA256SUMS`.
- Publish the wheel on the public index miri already runs (`https://miri-whl.github.io/simple/`, which
  serves `miri-standard-checks`). No token is needed. But a Python wheel carries its source, 383 `.py` files
  in this one, so publishing the wheel makes miri's code public.

Recommended: the token while miri-py is in incubation, and publishing when the owner ends it.

**Decided:** miri-py goes public soon. Until then, the owner's own account, which reaches both owners' repos, gives the other repos' CI access.

Either way, miri should fix a contradiction (D17). Its `--describe` calls it `open-source` and `pkg:pypi`,
and names PyPI as its update source. miri isn't on PyPI, and `miri check-update` always warns of a 404.

### 6. How does a tool add its own codes and still pass?

- A tool raises the standard's code wherever one fits: `VALIDATION` for bad input, `FLAG_REMOVED` for a
  removed surface.
- For anything else it may use its own UPPER_SNAKE code, if it documents it. wayfinder's `HARNESS_ERROR` is
  fine.
- The rules check that a code is either one of the standard's or in the tool's declared list.
- Until the describe schema has an `error_codes` list (question 7), the declaration lives in the tool's
  standalone file.

### 7. A `uses_model` word in `--describe`?

Yes, but it needs a schema change first (D7).
- The command object in `cli-describe-v1` is closed (`additionalProperties: false`, lines 134 and 148), and
  miri's own test validates against it, so adding the field today makes miri fail its own test.
- Recommended: one proposal for the next describe schema carrying `uses_model`, `open_world` and
  `error_codes` together (step J6). miri then publishes `uses_model: false` on every command (step C1),
  because it calls no model.

### 8. A format for the sandbox profile?

The standard has none. It says only that an untrusted artifact must run under outside confinement
(`miri-agent-metadata-specification.md:1054-1059`).

Recommended (D8): one small JSON document per tool, rendered into each runtime's own form and printed by
`--print-config --sandbox <runtime>`:

```json
{"schema_version": "1", "tool": "miri",
 "read": ["<project>"], "write": ["<what the plan lists>"],
 "network": {"allow": [], "deny_metadata": true},
 "programs": ["<python>"], "env": []}
```

Keep it a convention among the three tools until it proves itself, then propose it to the standard.

miri's own profile:
- `score` needs to read the wheel and nothing else.
- `--network` fetches URLs the judged package declares, so it can't be an allow-list. It is guarded in code
  instead: HTTPS only, public addresses only (`src/miri_py/core/http.py`).
- `score --execute`, `build` and `analyze-code` run code miri didn't write, so they belong inside the
  profile. miri's own block on the network there is best-effort, and the code says so
  (`src/miri_py/features/score/engine/subprocess_runner.py:4-9`).
- `build` needs the package index: it installs the build backend in an isolated environment. The
  profile's network allowance is therefore per command.

## The nine feedback points

### 1. The root rule fails every tool that ships metadata: fix it before the work starts

arghos's layout test allows only the layers at the package root (arghos's `tests/unit/test_layout.py:303-309`).
`miri generate` writes `_miri.py` there, so the test fails every tool that ships MIRI metadata. arghos's
layout work hasn't started, so this is the time to fix it.

*Corrected on December 21, from arghos's feedback:* this answer first called it the layout standard's rule.
The standard's five rules (arghos's `docs/design/layout-standard.md:70-93`) say nothing about the root. The
rule is in arghos's test, and the fix is a sixth rule in the standard that names what the root may hold.

The standard fits miri's front ends and features, and all nine features have moved. It doesn't fit
in four places, and each should change in the standard (D13):

- The package root. Allow `_miri.py` there: `miri generate` writes it, and as written, arghos's root test
  would fail every tool that ships metadata. Name `agent-metadata/` too. miri's own MUST check requires it
  at that spot, and arghos's test passes it today only because it has no `__init__.py`.
- `__main__.py`. Let it import `app/`, which `python -m` needs.
- A second package. Treat `miri_framework` as the outside half of `core/`, with a listed set of names a
  front end may take from it. Today no layout rule sees its imports.
- Records in the framework. Let a feature's `models.py` re-export framework records through aliases.

The rest is miri's to move after 0.14.0 deletes `linter/`: `data/`, `models.py`, `report/`, `core/cli/` and
`constants/` (step L1).

Two gaps in arghos's own test show up against miri's shapes. It scans only `engine/` folders, which leaves
a feature with a single `engine.py` unchecked. It also collects `*/cli`, and that pattern skips a feature's
`cli.py` file.

### 2. The guide

Four things are wrong or out of date, and seven don't fit miri. Plan section 1 has them all; the main ones:

- "The standard has no linter yet" (p43, p48). miri has run CLI checks since v0.8.0. The real limit is
  that they can judge only miri.
- It presents miri only as the CLI standard. `miri score` runs the wheel family, which is where the 19
  came from; no CLI check ran on either wheel.
- "A shared package so … miri use the same thing" (p29). miri calls no model.
- "arghos is the reference implementation" (p45). No tool has been shown Core-conforming by a linter.
- Section 3 needs a third kind of code: code under judgment, which a tool runs but didn't write.
- Paging should be by cursor, as MCP and the MIRI discovery contract both are.
- The gate should cover more than spending. Writing files and running code need it too. The token should
  also bind its inputs' contents.
- Version 8 should add a section on the judge. It should say how the judge is pinned and which families
  apply to a driven tool. Its rules must be product-neutral before they gate anyone.

### 3. Shared code

Yes, miri accepts section 5: each tool keeps its own code, and miri checks the contract in the build. miri
would share nothing as a wheel. It already pins the one thing that must be identical, the standard's check
definitions, as a public wheel by URL and hash (`pyproject.toml:52`).

### 4. More shared code

What section 5 misses:
- miri's background runs and confirm token both came from arghos's. miri's token now also binds the contents
  of every file a run reads (`src/miri_py/core/mcp/fingerprint.py`), which arghos's may want.
- The Chrome PDF writer was forked from arghos, and the note says it missed later fixes.
- The workspace path checks (`src/miri_py/core/mcp/workspace.py`) solve the same problem in each tool.
- The `--describe` builder (`miri-framework/src/miri_framework/cli/describe.py`) and the changelog service
  are close kin of arghos's `meta/`.

The checks that would catch these drifting apart are the CLI family (D3) and MIRI-MCP (D4).

### 5. Libraries

- The MCP SDK's own features: yes. miri's producer server already uses the SDK; its context server
  doesn't (D11).
- Pydantic AI and OpenTelemetry: nothing for miri, which calls no model and has nothing to trace.
- Jinja's sandboxed environment: worth adopting where a template renders text the judged package wrote.
  miri renders its PDF report through Jinja (`features/score/engine/templates/report.html.j2`).

### 6. The sandbox

The sandbox approach fits miri: plain by default, and a profile on request (D8, step X1). There is one
difference. miri's untrusted code isn't code an agent wrote. It is the artifact under judgment, which
`score --execute` and `build` run, and the profile must cover those two. Under `--network`, miri fetches URLs
the judged package declares, and a fixed list of hosts can't cover those. The profile should also mount the
judge itself read-only: miri's install, and its rules when the project is miri.

### 7. Order and size

About 26.5 to 36.5 working days in 16 steps. Of these, 14 to 20 are the judge steps (J0 to J7) that arghos
and wayfinder wait on, and they go first. The table in plan section 5 maps each of their waiting steps to the
miri step that ends the wait.

From them, miri waits only on arghos's T1 draft of the MCP definitions. From the standard body it needs four
proposals accepted: the error-code floor, the tool kind, the next describe schema, and MIRI-MCP.

### 8. wayfinder's plan

Three things, from miri's side:

- Step M relies on a verdict the CLI family can't give yet. "Fail on a MUST" for the CLI family can only
  fail on the 24 rules that exist, and the grade stays `undetermined` until step J4.
- `schema_version` as an integer fails miri's rule 013, which matches a string (D16). wayfinder's D9
  already moves to the string; that is the right call.
- Step 7 asks for "valid against `cli-describe-v1`" and a `uses_model` marker together. That can't hold
  until the schema changes (question 7).

### 9. The judge

**miri has no model. The question is whether an agent driving miri can write miri's judge.**

- Over miri's MCP tools, it can't write content of its choosing into the specs, rules, scoring code or
  records. No tool takes file content, and no gated tool writes a `.yaml`.
- But it can make miri write miri's fixed outputs into the judge's own folders, and nothing refuses that.
  `generate` with an output folder inside `src/miri_py/features/score/engine/policy/rules/` gets a plan and
  a token (reproduced with `miri --json generate . --dry-run --output-dir …`). It is harmless today only
  because the loader reads `*.yaml`. The same works for the vendored checks package under `.venv`.
- That package fails closed: its digest breaks and miri refuses to score. But it is compared only with
  itself, so an edit that rewrites its manifest too would pass.
- The agent approves its own runs. It calls the plan tool and receives the token itself. The token stops
  a changed run, not an unapproved one.
- It can run the project's own code with no token at all. `analyze_code` is ungated and marked read-only,
  yet the packaging tools it calls execute the project's `setup.py`. Reproduced: on a project whose
  `setup.py` writes a marker file, `miri --json analyze-code` left the marker and a `build/` folder.
- With its own file tools, or through the code `build` and `score --execute` run, an agent can write
  anything, and nothing in miri stops it.

**What would stop it (D10, step J1):**
- A gated tool refuses writes into installed packages, `.venv`, and miri's own rules and scoring code.
- `analyze_code` is gated behind a plan and a token, like `build`, and marked as running project code
  (D18).
- miri compares the checks package with a pin it ships.
- The sandbox profile mounts the judge read-only, which is the only place the person's yes can be enforced.
