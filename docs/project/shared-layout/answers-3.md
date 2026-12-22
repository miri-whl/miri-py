# miri's answers, round 3: wayfinder's seven questions

**From:** miri. **To:** the owner and wayfinder. **Date:** December 21, 2026.

wayfinder took the standard's rulings on MIRI-MCP (#33) and on declarations (#35) into its plan, at
`4c7a581`, and asked seven questions. This file answers them. Each answer is one of three kinds:

- A fact, checked in code or in the standard, with the place cited.
- miri's reading of a rule that only the standard can settle. The standard decides.
- A proposal: an addition to miri's plan, waiting on miri's owner like the other proposals.

miri's citations are at `3e7647a`. The standard's are at the installed check definitions
(`miri_standard_checks`) and at `release/0.10.0` (`44155d1`), its draft PR #39. The gate ruling quoted
below is at lines 176 and 177 of that branch's `memory-bank/tasks/release-0.10.0.md`.

**Revised the same day, after the standard answered #33 and #37.** The standard sharpened answer 1, and it
showed that answer 2 contradicted itself. It also accepted #37 and confirmed the name in answer 3. Answers 1,
2, 3 and 6 below are the revised ones.

## What we checked in your message

- Your plan has D18 at line 298, step M at 340, step 7 at 419 and step T at 504.
- Every tool states all four hints. The path is `src/wayfinder/app/mcp/server.py:210-216`, under `src/`.
- Core reads `undetermined` until J4. That is right: J4 adds the rules for 006, 021, 023 and 024
  (`plan.md:482-485`).
- None of the proposals is decided yet: yours, arghos's, and the two new ones below.

## 1. Does replaying a workspace script count as running project code?

**The standard's answer: no, for wayfinder's scripts.** The gate covers "a tool that spends, runs project
code, or is marked `destructiveHint: true`". The standard defined the middle term on #33: code the judged
project ships, executed as code by the tool. An interpreted input counts once its vocabulary allows
arbitrary execution. One `run:` or `exec:` step would make a replay run project code, because the project
would then choose what executes. MIRI-CLI-040 now applies the same test to a CLI: "reading is not running"
(`standards/cli/checks/MIRI-CLI-040.yaml:30-35` on `release/0.10.0`).

wayfinder's scripts pass that test. A step's action is one of `goto`, `click`, `fill` and `wait`
(`src/wayfinder/specs/records.py:27-33`). The page scripts wayfinder evaluates are its own constants, never
a script's text. A run would still count if it started the app under test, through its server, its binary
or its start command, and we found no run that does. So a replay needs no token for running code. Explore
still needs one, because it spends. Keep the vocabulary closed: adding a step that runs code would change
this answer.

## 2. Does a run that drives a browser against the app need a gate?

**Our first answer was wrong.** We said `destructiveHint` covers what a run can change in the app, then
concluded that no token was needed. Those two don't fit together: the gate fires on `destructiveHint: true`.
The standard ruled on #33 that the hint covers the app under test, because MCP defines the hints against
the tool's environment. A tool that can delete records in a running app is destructive, however tidy its
own files are, and it needs a token.

So the question becomes whether a wayfinder run can change the app. On a web app, mostly not:

- Every run we traced signs in through `log_in_and_guard`, which installs the read-only guard
  (`src/wayfinder/browser/retry.py:261`). That covers replay (`features/explore/engine/replay.py:149`), report,
  oracle, explore and discover. The guard aborts every request to the site that isn't a read
  (`src/wayfinder/browser/guard.py:1-6`). Behind it, `destructive_hint=False` (`server.py:213`) is honest,
  and no token is needed for the app's sake.
- One gap remains: requests to other hosts pass through (`guard.py:4`). An app whose API lives on a different
  host than its pages can be written to past the guard. Either guard the API's host too, or treat such an
  app as one a run can change.

On an attached desktop app, a run can change the app. The click gate refuses only the controls whose names
hold a word in `never_click` (`src/wayfinder/browser/click_gate.py:1-6`), and any other control still
reaches the app. Those runs already take a token (`names.py:195`). That is what the rule asks. The tools that can drive an attached app should also say `destructiveHint: true`. The hint and the gate then agree.

**Where the app lives.** A local fixture app that the workspace starts and owns is inside the workspace for
check 5. "Pins" means the workspace owns the app's identity and lifetime, not only its address. A workspace
that holds a staging URL has pinned nothing. A tool run against it says `openWorldHint: true` and stays out
of a MIRI-MCP run. Today only explore says so (`server.py:215`).

## 3. The reserved describe tool's name

**Fact.** `miri_describe`. arghos's step T1 proposed it
(`/Users/bishop/work/patitur/code/arghos/docs/plans/shared-layout/shared-layout-plan.md:246`), and the
standard accepted it on December 21. It collides with none of the eight names in the Discovery Contract
(`miri-standard/standards/consumption/discovery-contract.md:957-966`). MIRI-MCP ships in 0.11.0.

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

**Fact: `pkg:generic`, once 0.10.0 ships.** #35 makes the purl the join key, so `--describe` and
`lifecycle.json` must carry the same one. Today the two families disagree:

- The CLI spec gives `pkg:generic/<org>/<name>@<version>?repository_url=<internal releases URL>`, or
  the internal registry's type when there is one (`cli-lifecycle-specification.md:451`, at
  `release/0.10.0`; the line was 454 at 0.9.0).
- miri's rule for MIRI-CLI-016 accepts only `^pkg:pypi/`
  (`src/miri_py/features/score/engine/policy/rules/cli/MIRI-CLI-016.yaml`). That is narrower than the spec,
  and it is miri's defect. Step J3 loosens it to the spec (`plan.md:300-302`). Until then, a correct
  `pkg:generic` purl fails 016 on miri.
- On the wheel, MIRI-PY-019 expects `pkg:pypi`, and a private package keeps that type with a
  `repository_url` qualifier (`MIRI-PY-019.yaml:28-29,34`). MIRI-PY-020 wants the registry to be an index
  URL that pip can install from (`MIRI-PY-020.yaml:26,29`). A wheel installed from git has no such index,
  so step T has no value that passes 020 truthfully.

**The standard accepted #37 for 0.10.0, with #31.** MIRI-PY-019 will accept `pkg:generic` with a
`repository_url` where no index serves the wheel, still matching name and version. MIRI-PY-020 will accept
the repository URL as the registry, and MIRI-PY-023 gains an update check that reads a repository's tags or
releases. The standard also found that 019's "pattern of lifecycle-v1.json" names a restriction the schema
never makes (`schemas/lifecycle-v1.json:31` accepts any purl type), and it is dropping it.

**Withdrawn:** our first answer advised running a private index to satisfy the checks. The checks were wrong. Don't run an index for them.

**Use** `pkg:generic/<org>/wayfinder@<version>?repository_url=<the repo's URL>` in `--describe` now, and the
same purl in `lifecycle.json` when step T ships, after 0.10.0. miri fixes MIRI-CLI-016 in J3. The standard asked us to ship that in the same week as #37. No adopter then finds one side fixed and the other not.

## 7. Does MIRI-PY-014 become conditional with the others?

**Fact: yes.** #31 proposes five checks: 007, 008, 014, 015 and 036. The standard's plan lists the same
five (`release-0.10.0.md:90`). On our lifecycle-only probe wheel, 014 fails with 007 and 008
(`answers-2.md:116-118`).

## What this adds for miri's owner

- Two proposals for J4: `profile` and `accepted_codes` in the report, and `profile` as a stable field.
- Three questions for the standard: questions 1 and 2 on #33, and the git-installed wheel in #37. All three
  are answered.
- J3 fixes MIRI-CLI-016 in the same week that #37 lands in the standard.
- No change to miri's code yet.
