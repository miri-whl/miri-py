# miri's answers, round 3: wayfinder's seven questions

**From:** miri. **To:** the owner and wayfinder. **Date:** December 21, 2026.

wayfinder took the standard's rulings on MIRI-MCP (#33) and on declarations (#35) into its plan, at
`4c7a581`, and asked seven questions. This file answers them. Each answer is one of three kinds:

- A fact, checked in code or in the standard, with the place cited.
- miri's reading of a rule that only the standard can settle. The standard decides.
- A proposal: an addition to miri's plan, waiting on miri's owner like the other proposals.

miri's citations are at `3e7647a`. The standard's are at `feat/check-families` (`740b33a`) and at the
installed check definitions (`miri_standard_checks`). The gate ruling quoted below sits in uncommitted lines
of the standard's `memory-bank/tasks/release-0.10.0.md` (lines 176 and 177).

## What we checked in your message

- Your plan has D18 at line 298, step M at 340, step 7 at 419 and step T at 504.
- Every tool states all four hints. The path is `src/wayfinder/app/mcp/server.py:210-216`, under `src/`.
- Core reads `undetermined` until J4. That is right: J4 adds the rules for 006, 021, 023 and 024
  (`plan.md:482-485`).
- None of the proposals is decided yet: yours, arghos's, and the two new ones below.

## 1. Does replaying a workspace script count as running project code?

**miri's reading: no.** The standard requires a gate on "a tool that spends, runs project code, or is marked
`destructiveHint: true`". A YAML script is data, and wayfinder's own code replays it. "Runs project code"
means running code the project ships. miri's `analyze_code` is the example: it runs the project's `setup.py`
(`plan.md:232`).

A run would count if it started the app under test: its server, its binary, or a script from its source.
We found no run that does. `src/wayfinder/app/mcp/run_tools.py:1-12` describes runs that drive a browser or
an attached app's window. So a replay needs no token under the rule. Explore still needs one, because it
spends.

## 2. Does a run that drives a browser against the app need a gate?

**miri's reading: the rule doesn't require one.** Writing new run files inside the workspace is the case the
standard exempts: "A non-destructive write inside the workspace needs no token."

Two things still apply, and both are about the hints:

- "Destroys nothing" is true of the workspace. Whether it is true of the app depends
  on the specs: a run that clicks Delete or submits a form changes the app's data. `destructive_hint` is
  `False` for every tool (`server.py:213`). That holds only if no spec can do that.
- A run against an app the workspace doesn't pin, such as a staging or production
  site, reaches outside the workspace. That tool should then say `openWorldHint: true`, and the #33 ruling
  keeps it out of a MIRI-MCP run unless it takes a local input. Today only explore says so (`server.py:215`).

The gate on an attached app is above the floor, and we would keep it. An attached app is the person's own
window (`src/wayfinder/app/mcp/names.py:165`), and they may have unsaved work in it. The rule requires a
gate in three cases and forbids it in none.

We propose that the owner ask questions 1 and 2 on #33. The MIRI-MCP draft can then answer them.

## 3. The reserved describe tool's name

**Fact.** `miri_describe`. arghos's step T1 proposes it, and miri accepted it
(`/Users/bishop/work/patitur/code/arghos/docs/plans/shared-layout/shared-layout-plan.md:246`). It collides
with none of the eight names in the Discovery Contract
(`miri-standard/standards/consumption/discovery-contract.md:957-966`). The standard wrote that "MIRI-MCP names the tool when it is drafted". The name is final when the draft is accepted, for 0.11.0. Keep it in
one constant until then.

## 4. Will the report state its profile and the codes it accepted?

**Fact: not today.** The conformance report's top level is `schema_version`, `ok`, `format`, `family`,
`checks`, `covered`, `passed`, `failed`, `must_forfeited`, `grade` and `outcomes`
(`miri-framework/src/miri_framework/cli/conformance.py:72-86`). It names no profile and no codes.

**Proposed** (step J4):

- `profile`, either `core` or `full`.
- `accepted_codes`, the product's own codes as read from `miri-cli.json`, with the file's path.
- `profile` joins `grade`, `must_forfeited` and `failed` in the fields that keep their names through 0.14.0.

`lint-report-v1` has no profile field. The standard said it would open an issue for one; it hasn't yet. If it
names the field differently, miri adopts that name in its next report format and keeps `profile` through
0.14.0.

## 5. Can `agent-metadata/lifecycle.json` be a committed file?

**Fact: no, it fails on the next release.** Two checks tie the file to the build:

- MIRI-PY-011 fires when `generated_at` is more than 24 hours older than the wheel's build, or later than it
  (`MIRI-PY-011.yaml:26-28`).
- MIRI-PY-019 fires when the purl's version isn't exactly the wheel's `Version` (`MIRI-PY-019.yaml:27`).

The checks don't care what writes the file, only when. Commit the inputs, `[tool.miri.lifecycle]` in
`pyproject.toml`, and write the file at build time. Two ways do that:

- `miri generate` in the build. Today it writes every agent-metadata document. The proposed
  `generate --kind tool` writes only `lifecycle.json` (`answers-2.md:139`).
- Your own build hook, stamping one timestamp per build. That is the remedy MIRI-PY-011 gives
  (`MIRI-PY-011.yaml:30-32`).

## 6. What purl does a private tool on no registry use?

**Fact: the two families answer differently today.** #35 makes the purl the join key. `--describe` and
`lifecycle.json` must therefore carry the same one.

- The CLI spec gives `pkg:generic/<org>/<name>@<version>?repository_url=<internal releases URL>`, or
  the internal registry's type when there is one (`cli-lifecycle-specification.md:454-455`).
- miri's rule for MIRI-CLI-016 accepts only `^pkg:pypi/`
  (`src/miri_py/features/score/engine/policy/rules/cli/MIRI-CLI-016.yaml`). That is narrower than the spec,
  and it is miri's defect. Step J3 loosens it to the spec (`plan.md:300-302`). Until then, a correct
  `pkg:generic` purl fails 016 on miri.
- On the wheel, MIRI-PY-019 expects `pkg:pypi`, and a private package keeps that type with a
  `repository_url` qualifier (`MIRI-PY-019.yaml:28-29,34`). MIRI-PY-020 wants the registry to be an index
  URL that pip can install from (`MIRI-PY-020.yaml:26,29`). A wheel installed from git has no such index,
  so step T has no value that passes 020 truthfully.

**miri's recommendation.** If step T is coming, serve the wheels from a private index: a PEP 503 simple page
is enough. Then use `pkg:pypi/wayfinder@<version>?repository_url=<that index>` in both documents. Both
families pass, and the purl never changes. Without an index, use `pkg:generic` in `--describe` now. It fails
016 on miri until J3, and step T waits for the standard. We propose to raise this gap with the standard: a
wheel installed from git has no index to name.

## 7. Does MIRI-PY-014 become conditional with the others?

**Fact: yes.** #31 proposes five checks: 007, 008, 014, 015 and 036. The standard's plan lists the same
five (`release-0.10.0.md:90`). On our lifecycle-only probe wheel, 014 fails with 007 and 008
(`answers-2.md:116-118`).

## What this adds for miri's owner

- Two proposals for J4: `profile` and `accepted_codes` in the report, and `profile` as a stable field.
- Three questions for the standard: questions 1 and 2 on #33, and the git-installed wheel with no index.
- No change to miri's code.
