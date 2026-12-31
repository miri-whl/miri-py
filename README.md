# miri-py

<div align="center">
  <img src="assets/img/miri-green.png" alt="MIRI Standard" width="200"/>
</div>

Python implementation tools for the [MIRI Standard](https://github.com/miri-whl/miri-standard) — a linter that scores wheels against the standard's checklist, and generators that produce agent-readable package metadata.

## Overview

The MIRI Standard defines machine-readable metadata that Python packages can ship for autonomous agents. `miri-py` provides:

- **`miri score`** — the reference conformance linter: runs the standard's 43 active committee-defined checks (MIRI-PY-001…045) against a wheel and reports the two scores (Conformance and Health) with full provenance.
- **`miri generate`** — metadata generators that derive `agent-metadata/` documents (SDK manifest, usage patterns, lifecycle, API graph) from your package's source code. Generated values are evidenced from the source, never invented.
- **`miri build` / `miri init`** — project setup and MIRI-enhanced wheel building.
- **`miri consume`** — the reference *consumer*: reads an installed package's metadata the way the Consumption Map specifies, attributing every claim and recording every absence.
- **`miri mcp`** — the Discovery Contract surface over MCP, so an agent can query installed packages' metadata without importing them.
- **`miri serve`**: one project served to an agent over MCP. The agent scores the project's wheel, and once you approve each plan it generates the metadata and builds the wheel again.

## Where miri-py stands against the standard

The standard is four families, each scored on its own 100-point scale. We are
in a different position for each, and the difference matters more than the
numbers:

| Family | Checks | What miri-py is here | Current state | What the claim rests on |
| --- | --- | --- | --- | --- |
| `MIRI-PY-*` python-wheel | 43 | the **scorer** | **98% of 53** by default, grade **undetermined** (health 99.8, zero MUST failures; T2 parked pending corpus calibration — see the tier note below) | `miri score` run against our own wheel, plus the standard's own fixture arms — see the caveats below |
| `MIRI-CLI-*` cli | 43 | the **subject** | 43/43 pinned | our own tests |
| `MIRI-SURFACE-*` surface | 18 | the **subject** | 18/18 pinned | our own tests, driven against upstream fixtures |
| `MIRI-CONSUMER-*` consumer | 18 | the **subject** | 18/18 pinned | our own tests, driven against upstream fixtures |

**Read the third column before the fourth.** For `python-wheel` we implement
the scorer, so the number is measured. For the other three families no scorer
exists yet — the `miri-cli` conformance tool is not built — so miri-py is the
thing being judged, and the only evidence is tests we wrote about ourselves.
That is a weaker claim than a score, and labelling it as one would be the
"grading its own homework" pattern these families exist to expose. Each pinned
check names its id in a test (`@pytest.mark.conformance("MIRI-CLI-032")`), and
`poetry run python scripts/conformance_map.py` lists exactly which ids are
pinned and which are unclaimed. The unclaimed list is the remaining work, and
it is currently empty for all three families.

Three further honesties:

- **Our tier arithmetic now implements `scoring-v2`.** It did not until
  0.7.3. Implementing v2's renormalization produced a non-integer
  `effective_denominator`, which `lint-report-v1` forbids, so we kept v1's
  parked-in-T1 fold and recorded the deviation. The committee's answer was that
  the fraction belonged in a different field: `scoring-v2` uses "denominator"
  for two quantities, and tier arithmetic touches only the per-check *share*
  denominator. A tiered check contributes its full integer weight to the score
  denominator and its earned fraction to the numerator — which `scores.earned`
  now carries, so a reader can recompute the percentage.

  Liveness is then decided per run. A tier the run cannot judge at all leaves
  the ladder — as a tier parked awaiting calibration does — and the shares
  renormalize over what is left, so a check earning the highest tier that was
  *live* takes its full weight and is not docked for a ceiling our own run
  could not reach. Stopping short of a tier the run *could* have measured is
  the opposite case and takes part of the weight, which is what a schedule is
  for. Our first reading credited full weight to any check that merely
  applied; that cannot tell those two apart, and the committee declined it.
  Where a tier drops, `outcomes[].tiers_unassessable` names it, because
  otherwise `tier_earned: T1` at full weight is indistinguishable from T1 on a
  ladder that genuinely ended there. Our own wheel is the worked example:
  under `--execute`, `MIRI-PY-015` earns T1 with T3 unassessable and keeps its
  full weight, because the missing capability is ours rather than the
  publisher's.

- **There is no band, and that is the correct answer.** Standard 0.5.0 scores
  a percentage of the weight that was *assessed*, and withholds a grade where
  a MUST went unassessed. `MIRI-PY-015`, `036` and `040` are MUST-level,
  require execution, and are not conditional — so a run that cannot execute
  forfeits three MUSTs and cannot honestly claim conformance. The standard
  says so explicitly: *"run with `execution` available, or accept that a
  static-only run reports a score and no verdict."*

  The full ladder, measured on a wheel built from the source of 0.14.0 on
  December 28, 2026, against standard 0.12.0, checklist 0.3-draft @ `7cd5654`.
  The numbers move when the checklist does, so the caption names the checklist
  it was measured against:

  | Run | Score | Grade | Excluded | Forfeited |
  | --- | --- | --- | --- | --- |
  | `miri score` (default, offline) | 98% of 53 | undetermined | 10 | 9 |
  | `--network` | 96% of 55 | undetermined | 14 | 3 |
  | `--execute` | 98% of 63 | undetermined | 10 | 6 |
  | `--execute --network` | **97% of 65** | **gold** | 14 | 0 |

  Read the denominator with the percentage: 98% of 53 and 98% of 63 are the same
  score over different amounts of evidence, and the number alone does not say
  that. **`--network` lowers the score**, which is the model working: more
  evidence means more that can be found wanting. It reveals one SHOULD
  failure that a capability-less run could only forfeit: `027` (our
  `lifecycle.json` declares no security policy). One SHOULD fails at every level: `045`,
  because the wheel ships no precomputed code index.

  **Zero MUST checks fail at any capability level**, and with every capability
  the run forfeits nothing: `--execute --network` reaches **gold**. That is the
  precedence rule working. `MIRI-PY-030` and `034` need a previous release,
  and a networked run can ask the index and be told there is none — which
  *excludes* them, because the obligation never existed for a first release.
  Without the network the same checks are *forfeited*: identical arithmetic,
  different claim. An exclusion says the obligation did not exist; a forfeit
  says it existed and nobody checked, and a linter that cannot reach an index
  cannot tell a first release from an unreachable predecessor.
- **The consumer suite does not drive our own surface.** Consumer Conformance
  §6 forbids the reference consumer and reference surface sharing the code
  under test, and ours did. It now runs against recordings authored from the
  Discovery Contract, verified by breaking the surface and confirming the
  consumer suite does not notice.

## Installation

miri is not on PyPI. Each release on GitHub attaches the wheel and a `SHA256SUMS` file, so you can check what you
install before you install it:

```bash
curl -fsSLO https://github.com/miri-whl/miri-py/releases/download/v0.14.0/miri_py-0.14.0-py3-none-any.whl
curl -fsSLO https://github.com/miri-whl/miri-py/releases/download/v0.14.0/SHA256SUMS
shasum -a 256 --ignore-missing -c SHA256SUMS
pip install miri_py-0.14.0-py3-none-any.whl
```

[Install](docs/install.md) covers the other ways in, including a project's dev dependencies and another repository's
CI. To work on miri-py itself, clone it instead:

```bash
git clone https://github.com/miri-whl/miri-py.git
cd miri-py
make setup   # Poetry environment, dependencies, git hooks
```

### Claude Code plugin

The metadata is only worth generating if something reads it. This repo
is also a Claude Code marketplace, so the reader installs in two lines,
straight from GitHub:

```bash
claude plugin marketplace add miri-whl/miri-py
claude plugin install miri@miri
```

To try a change from a clone, give the clone's path in place of
`miri-whl/miri-py`.

That adds two MCP servers and a skill for each. One server exposes
installed packages' metadata. The other, `miri serve`, works on the
project Claude Code was started in. Four event bindings also speak up
when a dependency change is one the package's author flagged.
It stays silent in projects without miri, so it is safe to leave on
everywhere. See [plugins/miri/README.md](plugins/miri/README.md).

## 🚀 Quick Start

```bash
# Read an installed package the way an agent would (the consumer side)
miri consume PKG --task 3.2 --query NAME

# Score a wheel against the MIRI Standard checklist (the producer side)
miri score dist/pkg-1.0.0-py3-none-any.whl

# Machine-readable lint-report-v1 JSON
miri score pkg.whl --json

# Branded PDF report
miri score pkg.whl --format pdf -o report.pdf

# With capabilities enabled (both are off by default; see Capabilities below)
miri score pkg.whl --network --execute
```

`miri score` exits `0` for a conforming wheel and `1` otherwise, making it a drop-in CI gate. Every report pins the checklist version and the check-definitions commit SHA, so no score is ever detached from the standard text that produced it.

### Reading a package, as an agent

The two halves of miri answer different questions. `miri score` asks whether a wheel
you are publishing meets the standard. `miri consume` asks what an installed package
can tell you, and it is the half an agent writing code against that package uses.

```bash
miri consume --list                       # which installed packages ship metadata
miri consume PKG                          # task 3.1: what this package offers
miri consume PKG --task 3.2 --query NAME  # writing a new call
miri consume PKG --task 3.3               # what the newest releases changed
miri consume PKG --task 3.4 --query NAME  # diagnosing a failure
```

Pick the task by why you are asking; `3.2`, `3.3` and `3.4` each settle a named
symbol. `--query` takes a bare name, a member (`Client.send`), or a module-qualified
one, and searches when nothing matches exactly, so you do not have to know the
spelling first.

What it answers with:

- **How to call something**, reconstructed from the installed source rather than taken
  from the publisher's manifest. Where the two disagree it says so and tells you which
  to write against.
- **Who declares a member**, when you ask for a method by its bare name.
- **What the newest releases changed**, in the changelog's own words.
- **Which of its claims it could not confirm**, named rather than omitted.

Every answer is attributed. A publisher's claim and a reconstruction from source are
never printed as one voice, nothing in the metadata is executed, no URL is resolved,
and no file pointer a publisher declared is opened.

The full cycle, what it touches, and the measured value are written up in
[docs/assets/miri-consumer-cycle.pdf](docs/assets/miri-consumer-cycle.pdf) (four pages),
and the guide is [Read an installed package](docs/guides/read-an-installed-package.md).

### Scoring model

- **Conformance** — the earned share of the weight that was *assessed*, as a percentage, with a MUST gate: any MUST **failure** caps the score at 74 and makes the artifact non-conforming. Bands: Gold ≥ 90, Silver ≥ 75, Bronze ≥ 50, plus `undetermined`.

  Three checks (`MIRI-PY-001`–`003`) carry `scoring: gate`: they remain MUSTs and still make a failing artifact non-conforming, but they are weight 0 and enter neither side of the ratio. A precondition is not a measurement — every correctly built wheel earns them, so scoring them measured nothing.

  A check whose condition does not apply is **excluded** and leaves both sides of the ratio; not-applicable is not a pass. A check a missing capability left unassessed is **forfeited** and also leaves both sides. The arithmetic is identical and the claim is not: an exclusion says the obligation did not exist, a forfeit says it existed and went unchecked. A forfeited MUST yields `undetermined`, which is **not** non-conformance — the artifact is neither known to conform nor known to fail.
- **Health** — severity-graded violations under a versioned profile (`--profile`).
- **Skips are honest** — checks needing capabilities the run lacks are forfeited and reported with the standard's skip reasons, never silently passed.

### Capabilities (off by default)

| Flag | What it enables | Caution |
|------|-----------------|---------|
| `--network` | Live checks against the declared registry: PEP 740 attestations, VEX/security-policy URLs, published-versions lookups | Fetches package-declared URLs |
| `--execute` | Runs examples and probes discovery APIs in a subprocess | Executes the wheel's code with your privileges — use a disposable environment for untrusted wheels |
| `--previous-release wheel.whl` | The checks that compare two releases: migration-guide validity (`009`), silent removals (`030`), deprecation grace period (`034`), uncovered API delta (`043`) | — |

## Generating metadata

```bash
cd your-python-project
miri init                 # bootstrap MIRI configuration and structure
miri generate .           # generate agent-metadata/ from source
miri build                # build a wheel with metadata embedded
```

Generated documents include `sdk-manifest.json` (API index derived from the AST), `usage-patterns.json` (patterns extracted from your examples), `lifecycle.json`, and optionally `api-graph.json` (`--include-api-graph`). The `configuration` and `error_handling` manifest sections are emitted only when the source evidences them (environment variables the code actually reads, exceptions it actually raises).

## Guides

Task walkthroughs with real output, for when the reference is not the question:

- [Make a wheel agent-ready](docs/guides/make-a-wheel-agent-ready.md) — from an
  unadopted package to one that carries its own metadata
- [Gate your release](docs/guides/gate-your-release.md) — CI that refuses a
  release which changed the API and never said so
- [Evaluate a dependency](docs/guides/evaluate-a-dependency.md) — score a wheel
  you do not control, and decide
- [Read an installed package](docs/guides/read-an-installed-package.md) — what an
  agent gets from a package that ships metadata, and what each answer establishes
- [Drive miri from an agent](docs/guides/drive-miri-from-an-agent.md): the two
  MCP servers, the confirmation step, and serving over HTTP to a sandbox
- [Read the report](docs/guides/read-the-report.md) — what each section is for

## Command reference

| Command | Purpose |
|---------|---------|
| `miri score WHEEL` | Score against the MIRI Standard checklist (conformance + health) |
| `miri generate` | Generate `agent-metadata/` documents from source |
| `miri build` | Build a MIRI-enhanced wheel |
| `miri init` | Initialize MIRI structure in a project |
| `miri validate PATH` | Validate project structure and metadata; `miri init` creates the scaffold files it reports missing |
| `miri check PATH` | Quick compliance check |
| `miri doctor` | Environment and dependency diagnostics |
| `miri version` | Version info (single parseable line) |
| `miri consume PACKAGE` | Read an installed package's metadata as the reference consumer (`--task` selects a Consumption Map task, `--query` narrows to one symbol, `--list` shows which installed packages ship metadata) |
| `miri mcp` | Serve metadata over MCP on stdio (`--json` describes the surface without serving) |
| `miri serve` | Serve one project to an agent as MCP tools on stdio, or with `--http` over streamable HTTP behind a bearer token (`MCP_TOKEN`), each answering as its command's `--json` does. The read commands are free; `init`, `generate`, `build`, `score_execute` and `analyze_code` need the `confirm` token their plan tool returns, so an agent shows the plan before anything is written or run. Needs the `mcp` extra; `--print-config` prints the `claude mcp add` line |
| `miri check-update` | Compare against the release manifest (`--json` for the §5.1 document) |
| `miri changelog --since V` | Machine-readable release changes with structured deprecations |
| `miri --describe` | CLI introspection document (describe-v2) for agents: what each command writes, runs, reaches and raises |
| `miri analyze-code PATH` | Code-quality analysis through the external tools that are installed; `miri score` runs the standard's checks. pyroma builds the project, which runs its `setup.py` or build backend, so `--describe` marks the command destructive; `--dry-run` lists what would run |
| `miri conformance` | Run a standard check family (`--family cli|surface|consumer`) against miri itself, or the CLI family against another program with `--subject` |
| `miri trigger` | Answer one Agent Integration Contract event; reads `agent-event-v1`, always JSON |

Run `miri <command> --help` for each command's options.

### 🤖 **Machine Output (`--json`)**

Every core command accepts the same `--json` flag — on the command or at the
root (`miri --json <command>`). In JSON mode stdout carries only the payload;
human prose and diagnostics go to stderr.

```bash
miri version --json
miri check ./pkg --json
miri validate ./pkg --json
miri doctor --json
miri score package.whl --json         # same as --format json (lint-report-v1)
```

`--json` works on every command, including `generate`, `build`, `mcp`,
`analyze-code`, and `conformance`. Mutating commands (`init`, `generate` and
`build`) also accept:

- **`--dry-run`** — reports the plan the real run executes, and writes nothing.
  Preview and run read the same plan, so the preview cannot promise work the
  run skips.
- **`--expected-version VERSION`** — an optimistic lock. Proceeds only if the
  metadata on disk was generated for that version; otherwise it exits `3` with
  a `CONFLICT` payload naming both versions, having written nothing. A first
  run, with nothing on disk, is never a conflict.

Metadata files are written to a temporary and renamed, so an interrupted run
leaves either the old document or the new one — never half of either, and no
residue that blocks a re-run.

Every JSON payload carries a top-level `schema_version` (currently `"1"`,
versioned independently of the release) and an `ok` boolean. The value is an
integer string compared by exact equality — not `"1.0"`, which invites callers
to read it as a semver-ish range. Failures emit a structured error envelope
instead of prose:

```json
{"schema_version": "1", "ok": false,
 "error": {"code": "VALIDATION", "legacy_code": "INVALID_PACKAGE_PATH",
           "message": "...", "retryable": false, "suggestions": ["..."]}}
```

Error codes are a closed, documented set, so agents and scripts can branch on `error.code` while the
human-facing `message` stays free to change. miri raises the MIRI Standard's five codes wherever their meaning
applies (`standards/error-envelope.md` §4), and its own codes only for situations none of the five covers. A
caller that knows only the standard codes can branch on every miri error, and `retryable` says whether the
same call can succeed later.

The standard codes:

| Code | Meaning |
|------|---------|
| `VALIDATION` | Malformed or invalid input: a bad flag or argument, a path that is not a wheel or project, a `--since` that is not a version, an event that does not satisfy `agent-event-v1`. Fix the input |
| `CONFIRMATION_REQUIRED` | A destructive action was called without the confirmation it needs: `--execute` on a non-interactive run without `--yes` or `MIRI_EXECUTE=1`, or a gated MCP tool of `miri serve` without a valid `confirm` token from its plan tool. Nothing was written or run |
| `FLAG_REMOVED` | The command existed in an earlier release and was removed; `details` names the release, and the suggestions name the replacement, so this is distinguishable from a typo |
| `TRANSIENT` | The same call may succeed later (`retryable: true`). A gated MCP tool was called while another gated run was under way: the token was not spent, so call again once that run ends (`run_status` follows it, `cancel_run` stops it). After a run that changed the project, such as a build, the retry is refused with `CONFIRMATION_REQUIRED`; plan again |

`AUTH`, the fifth, is never raised: no miri surface takes credentials.

miri's own codes:

| Code | Meaning |
|------|---------|
| `VALIDATION_ERROR` | The project failed validation, so `build` refused to run, or the validator itself failed before producing a result. Not bad input, which is `VALIDATION` |
| `INIT_FAILED` | Project initialization could not complete |
| `DIAGNOSTICS_FAILED` | `doctor` could not complete its checks |
| `RENDER_FAILED` | A report renderer (e.g. PDF) failed |
| `CONFLICT` | `--expected-version` no longer holds — the metadata changed since you read it, and nothing was written. Exits `3` |
| `ANALYSIS_FAILED` | `analyze-code` did not complete — reported instead of an empty result, which would read as "analyzed and found nothing" |
| `GENERATION_FAILED` | `generate` stopped before or during writing metadata |
| `BUILD_FAILED` | `build` did not produce an artifact |
| `VERIFICATION_FAILED` | `build --verify` produced the wheel and the gate rejected it. Distinct from `BUILD_FAILED` because the artifact is on disk and `miri score` will explain why; `details.must_failures` names the checks |
| `NOT_IMPLEMENTED` | Command or mode is not available in this build |
| `INTERNAL_ERROR` | Unexpected failure; re-run with `--verbose` for details |

Renamed to the standard codes. Each still appears, for one minor release, as `legacy_code` beside the
standard code it became, so a caller branching on the old name keeps working (§7):

| Code | Published as |
|------|--------------|
| `USAGE_ERROR` | `VALIDATION` |
| `INVALID_PACKAGE_PATH` | `VALIDATION` |
| `EXECUTE_NOT_CONFIRMED` | `CONFIRMATION_REQUIRED` |
| `SURFACE_REMOVED` | `FLAG_REMOVED` |
| `BUSY` | `TRANSIENT` |
| `UPDATE_CHECK_UNAVAILABLE` | `TRANSIENT`. Reserved: an unreachable manifest is not an error, and `check-update` reports `update_available: null` and exits 0 |

A malformed event to `miri trigger` used to be `VALIDATION_ERROR`; it is now `VALIDATION`, with
`legacy_code: "VALIDATION_ERROR"`.

### 🚦 **Exit Codes**

| Exit code | Meaning |
|-----------|---------|
| `0` | Success — command completed; validation/score targets conform |
| `1` | Failure — non-conforming target, failed validation, unhealthy system, or command error |
| `2` | Usage or rendering error — bad flags/arguments, or a report renderer failed |
| `3` | Conflict — an `--expected-version` guard no longer holds; the command did not run and nothing was written |
| `130` | Interrupted by the user (Ctrl-C) |

`miri score`, `miri check`, and `miri validate` use exit `1` to
gate CI on non-conformance; parse the JSON payload for the details.

### 🚧 **Gating a CI pipeline — what to gate on**

Gate on the **booleans, not the composite number**:

```bash
miri score dist/your_package-1.0.0-py3-none-any.whl --json > report.json
jq -e '.scores.core_conforming' report.json           # the Miri Core gate
jq -e '.scores.health_detail != null' report.json
```

- **Gate on `core_conforming`** (or `is_conforming` for the full profile) plus
  the presence/coherence of `lifecycle.json`'s advisory sources. These are the
  security-relevant facts.
- **Read `core_undetermined` beside it.** `core_conforming` is `true` when no
  Core MUST failed. `core_undetermined` counts the Core MUSTs this run could
  not assess. A package is Core-conforming in the standard's sense only when
  that count is `0`. A run without `--execute` never assesses MIRI-PY-040.
- **Treat the 0–100 scores as dashboards, not gates.** The composite conflates
  security-relevant gaps with legibility gaps — a safe, well-maintained wheel
  can score 47 simply by shipping no agent metadata. Track the number over
  time; don't fail builds on it.
- **The MUST-failure count is the actionable signal** when a gate trips:
  `.must_failures` lists exactly what to fix, and the report's First-move
  section groups them by root artifact.
- **Never run `--execute` inside a gate.** It runs the wheel's code with the
  runner's privileges; the offline default forfeits execution checks honestly
  and still gates conformance. Reserve `--execute` for wheels you built
  yourself in that same pipeline (as miri-py's own CI does, with explicit
  `--yes` consent).

## Library Usage

Both entry points take a `Path`. They are annotated for one and a `str`
raises `TypeError` on the first path join, so the string form this example
used to show failed on its first line.

```python
from pathlib import Path

from miri_py import MetadataGenerator, MiriValidator

# Validate project compliance
result = MiriValidator().validate_project(Path("path/to/project"))

if result.is_compliant:
    print(f"✓ Project is MIRI compliant ({result.compliance_level})")
else:
    print("✗ Compliance issues found:")
    for error in result.errors:
        print(f"  - {error}")

# Generate metadata
MetadataGenerator(Path("path/to/project")).generate_all_metadata()
```

`validate_project` answers about a source tree. It says nothing about
checklist conformance, which is measured on a built wheel: for that, score the
wheel.

## Project Structure

A MIRI-compliant project includes:

```
your_package/
├── __init__.py              # Enhanced with discovery APIs
├── core.py                  # Your main code
├── examples/                # Required: at least quickstart.py
│   └── quickstart.py        # Required: imports the package, runs, prints
├── docs/                    # Optional: embedded docs
│   └── api_reference.md
└── agent-metadata/
    ├── README.md            # generated: what the directory holds, for a human
    ├── sdk-manifest.json    # generated: API index
    ├── usage-patterns.json  # generated: code patterns
    ├── lifecycle.json       # generated: identity, advisories, update check
    ├── migration-guide.json # deprecations derived from @deprecated; the rest is yours
    └── changelog.json       # YOURS to write; copied in from the file you name
```

`miri generate` writes the first four every run. **You write
`changelog.json`**: `MIRI-PY-041` is a MUST that fires once a previous release
exists, so a second release without one fails conformance. Keep the file in
your repository and name it in `pyproject.toml`:

```toml
[tool.miri.changelog]
source = "changelog.json"
```

`miri generate` and `miri build` then check it, stamp it and put it in the
wheel. [Gate your release](docs/guides/gate-your-release.md) shows the format.

`examples/` and `docs/` need no `__init__.py`. Earlier versions of this
listing showed one as required, and the validator reported a missing
`examples/__init__.py` as an error on trees whose wheels passed every MUST
(miri-py #52). The files must install **inside** the import package, which is
what your build backend's include configuration decides.

This repo additionally ships the Claude Code integration, which is not
part of a MIRI-compliant package — it is the consumer side:

```
miri-py/
├── .claude-plugin/marketplace.json   # this repo as a marketplace
└── plugins/miri/
    ├── .claude-plugin/plugin.json
    ├── .mcp.json                     # the miri-context MCP server
    ├── bin/miri_mcp.py               # resolves the project's miri
    ├── hooks/                        # the four event bindings
    └── skills/miri-wheels/SKILL.md
```

## Development

```bash
git clone https://github.com/miri-whl/miri-py.git
cd miri-py
make setup             # environment + hooks
make test-unit         # fast unit tests
make test-integration  # integration tests
make qa-quick          # formatting, critical errors, type safety
```

## Contributing

We welcome contributions! Please see [CONTRIBUTING.md](CONTRIBUTING.md) for guidelines.

## License

MIT License - see [LICENSE](LICENSE) for details.

## Links

- **MIRI Standard**: https://github.com/miri-whl/miri-standard
- **Issues**: https://github.com/miri-whl/miri-py/issues

---

**Status**: 🚧 Alpha - This project is in early development as part of the MIRI Standard initiative.
