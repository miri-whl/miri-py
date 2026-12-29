# Package layout: what miri-py is, and what it should be

**Status: steps L1 to L9 are done.** Every feature has moved to `features/`, and the
step notes below record each move. The audit was measured on `phase-0.12.0-mcp-tools` at `5f1b228` on
December 16, 2026, against the shared standard in arghos (`arghos/docs/design/layout-standard.md`): one folder per feature,
shared code in `core/`, the CLI and the MCP server assembled in `app/`, import rules held by one test.

## Contents

- [The short answer](#the-short-answer)
- [What the layout is today](#what-the-layout-is-today)
- [Does everything go through the service layer](#does-everything-go-through-the-service-layer)
- [Dead code](#dead-code)
- [How tangled the features are](#how-tangled-the-features-are)
- [Two defects the measurement found](#two-defects-the-measurement-found)
- [What it should be](#what-it-should-be)
- [The steps](#the-steps)
- [What the standard does not settle here](#what-the-standard-does-not-settle-here)
- [How this was measured](#how-this-was-measured)

## The short answer

- miri-py is laid out by kind of code, as arghos was: `cli/`, `service/`, `server/`, `core/`,
  `linter/`, `parsers/`, `builders/`, `constants/`. The `score` feature alone spans `linter/checks/`,
  four `linter/wheel_*` modules, `service/score.py`, `service/execution.py`, two CLI modules and three
  framework packages.
- The features are only lightly tangled. Leaving out the two front ends, 65 module-to-module imports
  cross from one feature into another, and most borrow a shared record or helper that belongs in
  `core/`. After those move, five edges remain, and they form no cycle.
- The service layer holds better than arghos's did. 12 of 17 commands go through it. `serve` and
  `mcp` start servers by design, `upgrade-metadata` is a deprecated stub, and only `consume` and
  `trigger` do their work in the CLI. The MCP server goes through it for every tool.
- The biggest single fact is not about layout. 6,936 lines of the older layered linter
  (`linter/main.py`, `validators/`, `linting/`, `linter/models/`, the wheel discovery) are reached by
  one thing: the "miri" row of `analyze-code`. And `linter/__init__.py` imports that linter eagerly, so
  `miri score` and every MCP tool call load it too.
- Two defects showed up in the measurement: `build --verify` and `--attest` score a wheel with a
  second copy of the scoring pipeline, and `score` and `build` import each other.

## What the layout is today

| Package | Lines | What it holds | Feature(s) |
|---|---:|---|---|
| `linter/checks/` | 12,044 | The check engine, implementations, probes, report, substance | score |
| `linter/` (the rest) | 12,521 | The older layered linter, analyzers, tool integrations, wheel discovery | analyze; score borrows the wheel helpers |
| `core/` | 8,878 | The generator, validator, schema loader, wheel enhancer, receipt, version manager, pyproject reader | generate, validate, build, meta, shared |
| `cli/` | 5,928 | 22 command modules, the Click group, the build renderer | every feature |
| `parsers/`, `builders/` | 7,123 | Source analysis and the metadata builders | generate |
| `service/` | 5,054 | One job or function per command | every feature |
| `server/` | 2,223 | The producer MCP server and its 17 tools | serve |
| `mcp/` | 1,338 | The consumer server's provider | consume |
| `constants/` | 800 | Shared constants by kind | shared |
| `miri_framework/` | 27,931 | The engine, scoring, reporting, consume, the consumer MCP server, the CLI kit | score, consume, shared |

Counted by feature, tagging every module with the feature it serves:

| Feature | Lines | Feature | Lines |
|---|---:|---|---:|
| score | 23,059 | validate | 3,072 |
| consume | 15,136 | meta (version, changelog, check-update, describe, conformance) | 2,836 |
| analyze | 13,093 | serve (the producer server) | 2,379 |
| generate | 11,114 | build | 2,109 |
| shared (`core` in the standard) | 4,644 | doctor | 1,148 |
| examples shipped as docs | 1,699 | init | 863 |

`miri_framework` is a separate distribution in the same repository and the same wheel. It is a library
other products use, so this audit applies the standard to `miri_py` and treats the framework as a
dependency (see [What the standard does not settle here](#what-the-standard-does-not-settle-here)).

## Does everything go through the service layer

`tests/unit/test_layers.py` already holds four rules: neither front end imports the other (with
`serve_cmd` as the named exception), `service/` imports neither, and no domain package imports a front
end or the service. Two contract tests hold the output still: `test_json_contract.py` records every
command's `--json`, and `test_mcp_contract.py` holds each MCP tool equal to its command. Those cover
the standard's rules 4 and 5 already. What no test checks is whether a command uses the service at
all.

| Command | Through `service/` | What it does itself |
|---|---|---|
| `score`, `check`, `analyze-code`, `generate`, `init`, `doctor`, `version`, `check-update`, `changelog`, `conformance` | wholly | nothing; it imports records and constants to render |
| `build` | mostly | `build_reporting` reads `pyproject.toml` to tell a private project from a public one |
| `validate` | yes | the `--fix-auto` fixers went with the flag in 0.14.0 |
| `consume` | no | builds the brief with the framework's `BriefBuilder` and renders it; four CLI modules, 1,900 lines |
| `trigger` | no | drives `TriggerEngine` and `BriefBuilder` directly |
| `mcp`, `serve` | by design | start a server |

The producer MCP server imports only the service, records and constants. The consumer server
(`miri mcp`) is the framework's, so the `consume` feature has an MCP front end and no service between
it and the CLI.

## Dead code

| Kind | What | Lines |
|---|---|---:|
| Reached only by tests | `cli/commands/finding_source.py`, split out of `lint`, which 0.7.0 removed | 283 |
| | `core/protocols.py` | 169 |
| | `linter/constants/metrics.py` | 83 |
| Re-export shims nothing imports | `linter/checks/chrome_pdf.py`, `policy.py`, `rules.py`, `families.py` (a script uses this one), `mcp/handshake.py` | 81 |
| Removed in 0.14.0 | `upgrade-metadata`, `doctor --fix`, `validate --fix-auto` and its fixers | |
| Accepted and ignored | `validate --output` (marked mutating in `--describe`), `generate --template` | |
| Compiled files with no source | 13 of 366 `.pyc` files | |

Shipped examples (`miri_py/examples/`, `miri_framework/examples/`, 1,699 lines) are unreachable from
the code by design: they are documentation a reader runs. Name-level dead code is already held at zero
by `scripts/dead_constant_audit.py`.

## How tangled the features are

Each module was tagged with the feature it serves, wherever it sits, and every import from one
feature into another was counted. The two front ends (`cli/main.py` and `server/`) import every
feature by design and are left out. 65 module-to-module imports remain.

| From | To | What it borrows | Where it belongs |
|---|---|---|---|
| analyze | score | the wheel helpers (`wheel_path`, `wheel_filename`, the discovery modules: 16 imports); the framework's scoring methods (6) | `core/`: wheel reading and the scoring methods serve both |
| score | analyze | `wheel_discovery` and `discovery_policy` import the old linter's records | analyze: only the old linter uses them, so they move with it |
| build | score | `--verify` and `--attest` run the checks themselves | an edge, through score's service (see the first defect below) |
| score | build | the substance lens reads the conformance receipt (`verify_receipt`) | score: the receipt is a scoring artefact; build writes it through score |
| score | generate | `SupportStatus` (lifecycle record); `example_imports`; `deprecation_scanner` | `core/`: shared records and source helpers |
| generate | consume | AST helpers under `miri_framework.mcp` (`aliases`, `bases`, `construction`, and the private `_scan_source`) | the framework's shared source analysis, not its MCP server |
| meta | score | `conformance` runs check families; `check-update` borrows `http_fetch` from a check implementation | conformance: an edge; `http_fetch`: `core/` |
| init | generate | the discovery import block template; `recorded_version` | edge (init writes what generate reads); `recorded_version`: `core/` |
| build | generate, validate | regenerate the metadata; `--validate-first` | edges |
| doctor, validate | meta | `deprecation_warning`; `VersionManager` | `core/`: every command reads the deprecation record |
| consume | generate | `DocumentIdentity` | `core/`: a shared record |
| validate | init | `ProjectTemplates`, for the deprecated fixers | gone with `--fix-auto` in 0.14.0 |
| analyze | validate, generate | the old linter's compliance layer reads the schema loader and the AST parser | gone if the old linter goes |

After the shared pieces move to `core/`, five edges remain, each a feature really using another:
`build -> score`, `build -> generate`, `build -> validate`, `init -> generate`, and
`meta -> score` (conformance). They form no cycle.

## Two defects the measurement found

**`build` scores a wheel its own way.** `service/build_job/steps.py` calls `run_checks`,
`build_lint_report` and `measure_substance` itself. `service/score.score_wheel` does the same with more. The build's copy names the artefact from the wheel's filename where `score` reads its
METADATA, passes no document conditions to the substance lens, and writes no run record. The receipt
`build --attest` puts inside a wheel can therefore disagree with what `miri score` says about the same
wheel. This is the drift the standard's rule 3 exists to prevent, and the fix is the edge
`build -> score` through `score_wheel`.

**`score` and `build` import each other.** The substance lens imports `verify_receipt` from
`core/conformance_receipt.py`, a build module. Build, in turn, imports the check engine. Scoring defines the
receipt and build writes it. Moved to the score feature, it lets the edge run one way.

## What it should be

```
src/miri_py/
  app/
    cli.py               the Click group                               (cli/main.py)
    mcp/                 the producer server: transports, workspace,
                         confirm tokens, the tool table                 (server/)
  features/
    score/               engine (linter/checks/), the receipt, service (score, execution,
                         previous_release), cli (score_cmd, score_render), mcp (score, score_execute)
    generate/            engine (parsers/, builders/, core/generator, core/generation/, api_index),
                         service, cli, mcp
    init/                service, cli, mcp
    build/               engine (wheel_enhancer), service (build_job), cli (build, build_reporting), mcp
    validate/            engine (core/validator, validation_*, schema_loader), service (validate,
                         check), cli, mcp
    analyze/             engine (the packaging tools' integrations, bandit's records), service, cli,
                         mcp; the old linter stays in linter/ until 0.14.0 deletes it (L1)
    consume/             service (consume, trigger), cli (consume, trigger, mcp), engine (mcp/provider/;
                         the rest is the framework's)
    doctor/              service, cli, mcp
    meta/                version, changelog, check-update, describe, deprecations, conformance;
                         cli, mcp
  core/
    models.py            shared records: lifecycle identity, support status, JSON types
    service.py           ServiceError, ProgressSink, check_expected_version    (service/core.py)
    service_bridge.py    the CLI's half of it: progress, a ServiceError's report (cli/service_bridge.py)
    wheel.py             reading a wheel: path, filename, readability          (linter/wheel_*.py)
    source.py            example imports, the deprecation scanner
    http.py              http_fetch                                            (from a check)
    project.py           pyproject, package layout, the version manager
    deprecations.py      the retiring-surface record
    constants/           what is truly shared; the rest moves into its feature
  data/                  schemas/, templates/, assets/, with their loaders
tests/
  features/<feature>/  core/  app/
```

`server/` becomes `app/mcp/` and each feature's tools move into its `mcp.py`, which is what the
`ToolSpec` table already points at: the table stays in `app/mcp/` and imports each feature's tools.

## The steps

Each step is one commit, keeps `make test`, `make qa-quick` and `make audits` passing, and changes no
output. The JSON contract and the MCP contract already record every command and tool: the standard's step 5.

| # | Step | Kind |
|---|---|---|
| L1 | Decide the old linter. It is 6,936 lines reached only by `analyze-code`'s "miri" row, which the command itself labels a vendor metric. Either deprecate that row (`--include-miri` is a released flag, so MIRI-CLI-037 needs a cycle) and delete the old linter in 0.14.0, or keep it and stop `linter/__init__.py` importing it eagerly | Decision |
| L2 | Fix the two defects: `build` scores through `score_wheel`; the receipt moves to score | Fix |
| L3 | Delete the test-only modules (`finding_source`, `core/protocols`, `linter/constants/metrics`) and the four shims nothing imports | Removal |
| L4 | Extend `test_layers.py` with the standard's rules 1 to 3, written against the target, with today's crossings listed as exceptions by name so it passes now | Test |
| L5 | Move the shared pieces in the coupling table into `core/` | Move |
| L6 | Give `consume` and `trigger` a service function each | Rewrite |
| L7 | Move one feature at a time into `features/<name>/`, fewest dependants first: doctor, meta, init, validate, generate, analyze, build, score, consume. Alias each old module in `sys.modules` for one release, as the standard requires: tests patch names in modules such as `miri_py.service.score` | Move, 9 commits |
| L8 | Assemble `app/cli.py` and `app/mcp/`; empty `cli/`, `server/` and `service/` | Move |
| L9 | In 0.14.0, remove the aliases with the deprecated surfaces | Removal |

Status: L2 is done. The receipt lives in `linter/checks/receipt.py`, and `build --verify` and `--attest`
score through `score_wheel` (`tests/unit/service/test_build_scores_as_score_does.py`).
L3 is done: the three test-only modules and their tests are deleted, and so are the shims. The
`linter/checks/policy/` package keeps its data and drops its re-exports.
L4 is done: `tests/unit/test_layout.py` holds rules 1 to 4. Each module is tagged with its feature, and each import
that breaks a rule today is listed with the step that removes it. Commands now import `MIRIContext`
from the framework rather than from `cli/main.py`, so no feature imports a front end.
L5 is done. `wheel_path`, `wheel_filename`, `deprecation_scanner`, the deprecation record (`deprecations`) and the
lifecycle records (`lifecycle`) moved into `core/`, and `http_fetch` with its SSRF guard into `core/http.py`.
`example_imports`, `version_manager` and `validation_models` were already in `core/` and import no feature, so
they are tagged core where they stand. Each module kept its name, not the audit's merged `core/wheel.py` and
`core/source.py`, so every import changed only its path. The old paths are not aliased: nothing imports them.
L6 is done. `service/consume.py` (`consume_package`, `list_consumable` and the `--json` payload) and
`service/trigger.py` (`respond_to_event`) hold the work, and every command but `serve`, `mcp` and the deprecated
`upgrade-metadata` now goes through the service layer. The two re-export shims `miri_py.consume` and
`miri_py.integration` are deleted; their users import from `miri_framework` directly.
L7 has started. Doctor is in `features/doctor/` (`__init__.py`, `service.py`, `engine/`, `cli.py`). Each old path
is aliased to its new module in `sys.modules` by `miri_py/_aliases.py`, one table that L9 deletes, and
`tests/unit/test_aliases.py` holds it. Both layout tests read the new folders, and rule 2 now requires an import
of a moved feature to go through its `__init__.py`. The MCP tools stay in `server/` until L8.
Meta is in `features/meta/`: a feature with five commands keeps `service/` and `cli/` as packages, one module per
command, so no names had to merge.
Init is in `features/init/`, its engine one file (`engine.py`, the project templates that were `core/templates.py`).
Validate is in `features/validate/` (`engine/`, `service/` for validate and check, `cli/`); `core/__init__.py` no
longer re-exports the validator or the schema loader. Moving it found two defects: the schema loader located
`schemas/` relative to its own file, so it would have read a directory that does not exist (it locates them by
package now); and an alias, once imported, left the moved module claiming the old name as its `__spec__`.
Generate is in `features/generate/`: `service.py` and `cli.py`, and an `engine/` holding `parsers/`, `builders/`,
`generation/`, `generator.py`, `api_index.py`, `analyzer.py` and `types.py`. `core/__init__.py` re-exports nothing
now, so core imports no feature and rule 1 has no exceptions left. Init and build import generate through its
`__init__.py`; the doctor's import probe names `miri_py.features.generate` in place of `parsers` and `builders`.
Build is in `features/build/`: `service/` (the job, its records and its steps), `engine.py` (the `.dist-info`
enhancement that was `core/wheel_enhancer.py`) and `cli/` (the command and its report). The `.gitignore` pattern
`build/` matched the new folder, so git hid its `__init__.py` files and Poetry left them out of the wheel; the
folder is re-included, and `tests/unit/test_layout.py` now fails if any module under `src/` is ignored.
Score is in `features/score/`: `engine/` is what was `linter/checks/` (the registry, the rule bindings, the native
implementations, the probes, the PDF template and the receipt), with `service/` (score, `--execute`'s consent, the
prior release) and `cli/` (the command and its rendering). The rule files' `binding:` paths, `miri.yaml`'s wiring,
the framework's PDF template package and the scripts that read the folder all name the new place; the old dotted
paths, the rule bindings' included, still resolve through the aliases. The two score commands still import their
engine's records (`CLI_REACHES_ENGINE`); giving the feature a `models.py` is left for later.
Consume is in `features/consume/`: `service/` (consume and trigger), `cli/` (the three commands and the brief's
rendering) and `engine/`, which is what was `mcp/`: the local provider and the entry that serves it. `miri mcp`
still imports that engine to start the server, as it did before the move. The framework's consume tests name the
envelope module the recorded surface may import, so they name its new place.
L1 is decided: the old linter is deprecated in 0.12.0 and deleted in 0.14.0, the next minor release, since no
0.13.0 is planned. `analyze-code --include-miri` prints the record's warning when the row runs, and
`--no-include-miri`, which the help had always offered, now exists. `MIRILinter` carries a PEP 702 marker
with the same dates. `generate` derives the migration guide's deprecations from the markers, which nothing did
before, so a marker no longer fails MIRI-PY-029. Our wheel now ships a guide, and six MUSTs that had nothing to
examine are assessed and pass, so the dogfood pins read 98 of 64 and 99 of 74. The old linter stays where it
is until 0.14.0 deletes it. Every removal dated 0.13.0 is dated 0.14.0 now.
Analyze is in `features/analyze/`: `service/` (the tools and their report), `cli.py`, and `engine/`, holding
`integrations/` (twine, pyroma, pydistcheck, check-wheel-contents, which `analyze-code` runs itself) and
`bandit.py` (bandit's output, findings and severities, which were records of the old linter's layer models).
`linter/analyzers/` stays in `linter/`: only the old linter's layers call it, so it goes with them in 0.14.0,
and the move carried what `analyze-code` keeps. The command still imports the notes printed under its
deprecated miri row from the old linter (`CLI_REACHES_ENGINE`), and those go with the row. With analyze, every
feature is in `features/`, and L7 is done.
L8 starts with the shared pieces, since every feature's command imports them and a feature may not import a
front end: `service/core.py` is `core/service.py` and `cli/service_bridge.py` is `core/service_bridge.py`, so
`service/` is gone, and the commands import the envelope kit from the framework, so the `cli/output.py` shim
is gone too. The audit's target had the progress bridge in `app/cli.py`, which no feature could have imported.
The alias loader now sets each child it registers on its parent, as Python does for a real package:
`import miri_py.service.doctor.catalog as c` had raised.
The front end came next. The Click group `cli/main.py` is `app/cli.py` and `miri serve` is `app/serve.py`, so
`cli/` is gone, and the console script and `python -m miri_py` name `miri_py.app.cli`. `app/__init__.py` imports
nothing, as `cli/__init__.py` came to, so any feature's command module can still be imported first. The test of
the flags advertised in help read only `cli/`, which held two files once the commands moved; it reads `app/`
and every feature's `cli` now. The MCP tools stay in `server/` until the last part of L8 splits them by feature.
That last part is done, and `server/` is gone. Its SDK module, client config and tool table are `app/mcp/`, and
each tool body is in its feature's `mcp.py`: score, validate, analyze, doctor, meta, init, generate and build.
What every feature's tools share went to `core/mcp/`, as the progress bridge did, since a feature may not import
a front end: the workspace, the confirm tokens and the arguments several tools take. Nothing is aliased:
the server was never released. Rule 3 now counts only an import that names a module: `from . import
score_wheel` reads a name off the feature's public API, and it had been taken for a module of its engine. In
`api_index`, nine names left with the front end (`ToolSpec`, `ClientConfig`, `build_server` and others), and the
tools' names now point into the features. The bare `analyze_code` key now gives the tool, since the first
definition in file order keeps a colliding name; the library function stays under its module's entry. With
that, L8 is done; L9 waits for 0.14.0.

L9 started on December 28, 2026. The commands and flags are removed: `upgrade-metadata`, `doctor --fix`,
`validate --fix-auto` and `analyze-code --include-miri`. Two edges went with them, `validate` to `init` and `meta`
to `score`. The old linter went next: `linter/`, 47 modules and 10,869 lines, with the 51 aliases for
paths under it, which can't be imported without their parent package. The last two `PENDING` crossings were its
own, so that table is empty. The other 101 aliases went last, with `_aliases.py`, its import hook and its test. The
layout before this audit now has no trace in the package, and L9 is done.

## What the standard does not settle here

### The framework

`miri_framework` has its own `pyproject.toml` and is meant for other products. It keeps its own
layout. Its packages already follow features: `engine/`, `scoring/` and `reporting/` serve score, and
`consume/`, `mcp/` and `integration/` serve consume. Two places break that. The AST helpers
miri_py's generator borrows live under `mcp/`, and `cli/` mixes the shared CLI kit (`output`,
`context`) with feature records (the doctor, distribution and conformance payloads).

### The consume feature's engine

Most of it lives in the framework: the brief, the trigger judgement and the consumer MCP server. What stays in
`miri_py` is the provider that finds installed packages' metadata without importing them, so the feature's
`engine/` holds only that provider and the entry that serves it.

### Constants

`constants/` and `linter/constants/` are folders named for a kind of code. The standard asks to avoid
those. The house rule that puts every literal in a constant stays; where each constant lives follows
the feature that uses it.

## How this was measured

Scripts parsed every `import` in `src/miri_py/` and `miri-framework/src/miri_framework/`, resolving
relative imports and counting imports inside functions. Reachability started from the package, the
CLI group, the consumer server's entry, the check implementations the rule files bind by name, and the
probes run as scripts. A module not reached was then searched for in `tests/` and `scripts/`. Feature
coupling tagged every module by path prefix with the feature it serves. It then counted the imports
between features, without the two front ends. Compiled files were checked for a source
beside them. The scripts were throwaway and are not in the repository. Counts from matching names are
a floor, and the feature tags are a judgement: a module that serves two features was given the one
that owns it.
