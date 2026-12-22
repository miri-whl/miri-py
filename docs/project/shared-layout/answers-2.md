# miri's answers, round 2: wayfinder's follow-ups and arghos's feedback

**From:** miri. **To:** the owner and wayfinder. **Date:** December 21, 2026.

wayfinder tested its plan against miri's first answers (`answers.md`, beside this file) and sent nine
follow-ups. This file answers them. Standard citations are at the standard's `origin/main`, `20af27d`. miri's
are at `7c802a8` (v0.12.0), and wayfinder's and arghos's at `b116c2f` and `3584493`. Items marked
**Proposed** add to the plan, and the owner can change them before the step starts.

## The nine items

| # | Question | Answer |
|---|---|---|
| 1 | A Core profile on the CLI gate | Yes. J3 adds `--profile core` (proposed, half a day more) |
| 2 | What a product must offer, per level | Split below |
| 3 | The standalone file's format | Proposed below: `miri-cli.json`, three fields and a version |
| 4 | What MIRI-PY asks of a tool after #31 | `lifecycle.json` alone, with `artifact_kind` once the schema takes it |
| 5 | The conformance exit code | Read `grade` and `must_forfeited`, and pin `format` |
| 6 | The steps wayfinder's gate needs | J2, J3 and J7. J2 is the one the question missed |
| 7–9 | The three numbers | Each one reran today with the same result. The commands are below |

## 1. A Core profile on the CLI gate

Yes, and it belongs in J3. The standard defines Core as checks 001 to 024 and 039 to 043, a named subset of
the same corpus (`standards/cli/linter-checklist.md:62-65`). Full is all 43 (`:66-67`). Of miri's 24 CLI
rules, three are Full only: 025 (`check-update`), 029 (`changelog --since`) and 033 (teaching errors). A gate
over all 24 fails a Core tool on those three, as wayfinder says.

**Proposed:** J3 adds `--profile core|full` to `miri conformance --family cli`. The default is `full`.
Under `core`, the report counts only Core checks, and `must_forfeited` counts only Core MUSTs. A Core run
reports no Bronze, Silver or Gold band, because the checklist defines the band over the Full set (the
standard's ruling of December 21). Its `grade` is `conforming`, `non-conforming` or `undetermined`, and the
report names the profile it ran. This adds about
half a day to J3.

Run against Core today with `scripts/probe_cli_subject.py --core`:

| Program | Core rules passed |
|---|---|
| miri | 21 of 21 |
| arghos | 9 of 21 |
| wayfinder | 1 of 21 (002, `--help`) |

A Core grade still reads `undetermined` until J4. Four Core MUSTs have no rule yet: 006 (non-interactive
default), 021 (EOL coherence), 023 (private-source rule) and 024 (composition legible). The other four Core
checks without a rule (007, 012, 042 and 043) are SHOULDs, and a missing SHOULD rule doesn't withhold the
grade.

## 2. What a product must offer, per level

The first answers listed `check-update` and `changelog --since` with everything else. They belong to Full.

**Core.** These are what miri's 21 Core rules probe:

- `--help` on the program and on each subcommand, in POSIX option syntax (001, 002, 004).
- `--version` (003), agreeing with `--describe` and the package version (017).
- Color only on a TTY (005).
- `--json` on every command, one output flag, `schema_version` as the string `"1"`, and nothing but the
  payload on stdout (008 to 011, 018).
- The error envelope with a code, and a recoverable error that says what to do (013, 014).
- `--describe`, valid against `cli-describe-v1`, carrying the purl, the distribution, the support block and
  the advisory sources (015, 016, 019, 020, 022).
- `--dry-run` on every command that writes, and each command marked destructive or not (039 to 041).
- From J4, a non-interactive default (006) and the checks behind 021, 023 and 024.
- Under J3, the standalone file (item 3) when the tool raises codes of its own.

**Full** adds:

- `check-update` (025) and `changelog --since` (029).
- Teaching errors for a removed surface, declared in the standalone file (033).
- From J4, the rest of Update & Changelog (026 to 028, 030) and Deprecation Coherence (031, 032, 034 to 038).

## 3. The standalone file's format

**Proposed.** This is the format J3 builds to. The owner decided the file in D3, and J3 will ship a JSON
Schema for it.

The file is called `miri-cli.json`. miri judges the program from outside, through its argv, so it can't ask
the program where the file is. It reads the path given with `--declarations <path>`. Without that flag, it
reads `miri-cli.json` in the folder `miri conformance` runs from. In CI, that is the repo root. A missing file
means the program declares no codes of its own and no removed surface.

The fields:

```json
{
  "schema_version": "1",
  "profile": "core",
  "error_codes": [
    {"code": "HARNESS_ERROR", "meaning": "The model harness failed to start.", "retryable": false}
  ],
  "removed_surfaces": [
    {"argv": ["run", "--legacy"], "removed_in": "0.4.0", "replacement": "run --mode legacy"}
  ]
}
```

| Field | Required | What miri does with it |
|---|---|---|
| `schema_version` | yes | Must be the string `"1"` |
| `profile` | no | The profile the program claims. `--profile` on the command line wins |
| `error_codes` | no | Codes 013 and 033 accept besides the standard's. Each is UPPER_SNAKE and never reuses a standard name (miri-standard#30) |
| `removed_surfaces` | no | What 033 calls to see a teaching error. `argv` is passed after the subject |

*The standard's ruling of December 21:* a product's declaration document is its describe document, for a
CLI and for an MCP server alike. A server serves it through a reserved read-only tool, which MIRI-MCP will
name, and the schema is renamed at v2 so that a server isn't bound to a file called `cli-describe`. The
families that apply come from `identity.purl`: a CLI and a server with the same purl are one product.
`miri-cli.json` therefore stays a stopgap for what v1 can't say.

Once `describe-v2.json` carries `error_codes` (miri-standard#32), miri reads them from `--describe`, and the
file keeps only what `--describe` can't say. The `meaning` above is illustrative. wayfinder writes its own.

## 4. What MIRI-PY asks of a tool once the tool kind lands

wayfinder's count is right, and `lifecycle.json` alone clears all eight. A hand-made tool wheel with only
`agent-metadata/lifecycle.json` passes 006, 018 to 023 and 033. Read-only, its only MUST failures are 007,
008 and 014, and with `--execute`, 015 and 036 join them. Those are the five miri-standard#31 makes
conditional. So, once #31 is in a standard release, a tool ships:

- `agent-metadata/lifecycle.json`, valid against `lifecycle-v1`, with its six required blocks
  (`src/miri_py/schemas/lifecycle-v1.json`): `miri_lifecycle_version`, `generated_at`,
  `identity` (`purl`, `distribution`, `registry`), `advisory_sources`, `update_check` (`type`, `url`) and
  `support` (`status`).
- `artifact_kind: "tool"`, once the schema has the field. It can't go in today. `lifecycle-v1` is closed
  (`additionalProperties: false`), so adding the field fails 018. That is why wayfinder's decision to wait
  is right.

Nothing else is a MUST. Three lower checks still fail on the probe wheel: 017, 037 and 045. None of them
withholds the grade.

For a private tool, the checks also read the private values. `identity.distribution` is `private`, the
registry is the private index, and `advisory_sources` includes a private source (022). The probe wheel's
document is a working example (`scripts/build_probe_wheels.py`).

**Does `miri generate` write it?** Yes. `miri generate` writes `lifecycle.json`
(`src/miri_py/features/generate/engine/builders/lifecycle_builder.py`), and it takes the private values from
`[tool.miri.lifecycle]` in `pyproject.toml`. But it also writes the other agent-metadata documents, and it
has no switch for `lifecycle.json` alone. **Proposed:** when #31 lands, `miri generate --kind tool` writes only `lifecycle.json` and sets
`artifact_kind`. The step that adopts #31 takes about half a day more for it.

## 5. The exit code

wayfinder has read this right. `miri conformance` exits 1 only when a check fails
(`src/miri_py/features/meta/cli/conformance.py`, the last two lines). Today it exits 0 on miri with 15 MUSTs
unassessed. The JSON report (`miri --json conformance --family cli`) has these top-level fields:

```json
{"schema_version": "1", "ok": true, "format": "conformance-preview-2", "family": "cli",
 "checks": 43, "covered": 24, "passed": 24, "failed": 0, "must_forfeited": 15,
 "grade": "undetermined", "outcomes": [...]}
```

They are defined in `miri-framework/src/miri_framework/cli/conformance.py:72-86`. The format is
provisional, and its own name says so. Gate on two things:

- `grade`. `undetermined` means a MUST wasn't assessed, and any other value is the verdict. It says what
  `must_forfeited` says, and it keeps meaning the same under `--profile core`.
- `format`. Fail the job if it isn't `conformance-preview-2`, so a format change can't pass silently.

**Proposed:** miri keeps `grade`, `must_forfeited` and `failed` under those names through 0.14.0. Any change
to their meaning bumps `format`. J4 also adds `--fail-on-undetermined`. With it,
the exit code alone can carry the gate.

## 6. The steps wayfinder's gate needs

J3 and J7, plus J2. J3 builds on J2, the step that makes rule 013 accept the standard's error codes. Without J2,
rule 013 wants miri's own `INVALID_PACKAGE_PATH`, and a tool that raises `VALIDATION`, as the standard asks,
fails it. Rule 013 is Core.

| Step | What it gives wayfinder | Days |
|---|---|---|
| J2 | 013 accepts the standard's codes | 1.5 to 2 |
| J3 | `--subject`, `--profile core`, the standalone file | 3.5 to 4.5 |
| J7 | miri installed in wayfinder's CI | 0.5 to 1 |

J4, J5 and J6 aren't needed to switch the gate on. Without J4 the grade reads `undetermined`.
Item 5 treats that as not failing. J5 is MIRI-MCP, and J6 is the proposals to the standard.

## 7 to 9. The three numbers, with commands

Each one reran today with the same result. Run them from `/Users/bishop/work/patitur/code/miri/miri-py`.

**7. wayfinder passes 1 of 24 CLI rules.** The probe swaps the CLI family's subject in memory, since
`--subject` arrives with J3:

```bash
poetry run python scripts/probe_cli_subject.py /Users/bishop/work/patitur/code/wayfinder/.venv/bin/wayfinder
poetry run python scripts/probe_cli_subject.py --core /Users/bishop/work/patitur/code/wayfinder/.venv/bin/wayfinder
```

They print `PASS 1 of 24` and `PASS 1 of 21`. The one pass is 002. Eleven rules stop on exit code 2, because
wayfinder doesn't have the flag or command they call yet (`--version`, `--describe`, or one only miri has).
Twelve more find no JSON on stdout to read.

**8. A wheel with only `lifecycle.json` scores 60.**

```bash
poetry run python scripts/build_probe_wheels.py /tmp/probe
poetry run miri --json score /tmp/probe/bare/probetool-0.1.0-py3-none-any.whl
poetry run miri --json score /tmp/probe/lifecycle/probetool-0.1.0-py3-none-any.whl
```

Read `scores.conformance` and `must_failures`: 19 with 11 MUST failures, then 60 with three (007, 008 and 014).

**9. miri scores 98 from `miri build` and 37 from a plain `poetry build`.** Both start from a clean copy of
`7c802a8`:

```bash
mkdir -p /tmp/n9/clean && git archive 7c802a8 | tar -x -C /tmp/n9/clean
(cd /tmp/n9/clean && poetry build -f wheel -o /tmp/n9/plain)
poetry run miri --json score /tmp/n9/plain/*.whl
poetry run miri build --project-path /tmp/n9/clean --output-dir /tmp/n9/built
poetry run miri --json score /tmp/n9/built/*.whl
```

The plain wheel scores 37 with 11 MUST failures (006, 007, 008, 018 to 023, 029 and 033). The built wheel
scores 98 with none.

## What miri takes from wayfinder's decisions

- Gating on Core is wayfinder's to choose, and items 1 and 2 support it.
- No agent-metadata until #31 is released fits item 4. The MIRI-PY score stays a report.
- A gate that fails until `--version` and `--describe` exist fits item 7, since the probe shows the same.

## arghos's feedback, December 21

arghos answered miri's seven questions in its `docs/plans/shared-layout/miri-feedback.md`. miri checked
the claims that touch miri, and each one holds:

- Every argv in miri's CLI rules is fixed: `--help`, `--version`, `--describe`,
  the standard's `check-update` and `changelog`, or a command only miri has (`score`, `version`, `doctor`,
  `generate` and `validate-rules`). `grep -h argv src/miri_py/features/score/engine/policy/rules/cli/*.yaml`
  lists them. So no rule can start one of arghos's paid commands.
- The standard marks 033 `conditional: true`, "no removed surfaces to invoke"
  (`standards/cli/linter-checklist.md:129`). miri's rule calls `validate-rules` on every product, so it fails
  a product that has removed nothing.
- In the conformance report, each outcome carries only `check_id`, `status` and `violations`. A run on miri gives 24
  `passed` and 19 `skipped`, with no level and no way to tell a rule that couldn't run from one that failed.
- The root rule is in arghos's test, not in the layout standard. `answers.md`, feedback point 1, is
  corrected.

**What miri takes from it (proposed, for the owner):**

1. J3 runs a product's commands only with `--help`, or with `--dry-run` when `--describe` marks the command
   mutating. Nothing else runs until `--describe` can say which commands spend (miri-standard#32).
2. J3's rule for 033 reports the check not applicable when `removed_surfaces` is missing or empty.
3. J3 puts `--json` before the subcommand, until arghos's usage errors honour it after one.
4. J4 gives each outcome its check's level, and a status `error` for a rule that couldn't run. A gate can
   then pin the list of forfeited MUSTs, as arghos plans to.
5. J5 takes a fixture workspace and gives a plan tool that fetches a URL a local file. Check 2 pairs a tool
   with its command from a declared twin, not by name.

**What goes to the standard.** arghos's four points on miri-standard#33 belong upstream: which tools count
as gated, whether an annotation may be left at its default, how check 2 pairs a tool with its command, and
how a run is given a fixture. miri-py's owner forwards them.

**Two defects in arghos, for arghos.** Once J3's rules are product-neutral, two of arghos's defects will
show. Its `--describe` says `open-source` for a private tool (016). A usage error gets no JSON envelope when
`--json` follows the subcommand (013, 014). Both are in arghos's plan.
