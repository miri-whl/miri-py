# Architecture

miri-py is one command-line tool, `miri`, over two pipelines. The generator writes the agent metadata a wheel ships.
The linter scores a built wheel against the MIRI Standard's checklist. Both live in `src/miri_py/`, and the console
entry point is `miri_py.app.cli:main`.

The engine under the linter is `miri_framework`, a separate package kept in `miri-framework/` in this repository. It
loads check definitions, runs them, scores the outcomes and renders reports, and it knows nothing about wheels in
particular. miri-py supplies the wheel-specific parts.

The checks belong to the standard. miri-py reads them from the standard's own `miri_standard_checks` package.
`pyproject.toml` pins that package to the 0.8.0 release wheel by URL and SHA-256.

```mermaid
flowchart TB
  SRC["Package source"] --> GEN["features/generate/<br/>miri generate"]
  GEN --> META["agent-metadata/ in the package"]
  META --> WHL["Wheel<br/>miri build"]
  DEF["miri_standard_checks<br/>the standard's definitions"] --> REG["Check registry"]
  RULES["Rule files<br/>policy/rules/python-wheel/"] --> REG
  WHL --> CTX["WheelContext"]
  REG --> RUN["Runner<br/>miri score"]
  CTX --> RUN
  RUN --> SC["Conformance and Health"]
  SC --> REP["lint-report-v1<br/>console, JSON or PDF"]
```

## The CLI

`src/miri_py/app/cli.py` defines the `miri` group and registers seventeen commands. Each command lives in its feature
under `features/` and uses `rich-click`, and a shared context object carries the Rich console; `app/serve.py` holds
`serve`, the producer server's entry. `miri --describe` prints a machine-readable description of every command.

| Group | Commands | Code |
|---|---|---|
| Generation | `init`, `generate`, `build` | `features/init/`, `features/generate/`, `features/build/` |
| Scoring | `score` | `features/score/` (`engine/` holds the checks) |
| Project checks | `validate`, `check` | `features/validate/` (`engine/validator.py`) |
| Code quality | `analyze-code` | `features/analyze/`; its deprecated miri row runs `linter/main.py` |
| Agent surfaces | `serve`, `mcp`, `consume`, `trigger` | `app/serve.py`, `app/mcp/` and each feature's `mcp.py` (serve), `features/consume/`, `miri_framework.mcp`, `miri_framework.consume`, `miri_framework.integration` |
| Self-test | `conformance` | `features/meta/cli/conformance.py`, `miri_framework.cli.conformance` |
| Maintenance | `upgrade-metadata`, `doctor`, `version`, `check-update`, `changelog` | `features/meta/`, `features/doctor/` |

## The generator

`miri generate PACKAGE_PATH` analyses a package's source and writes `agent-metadata/` inside the package. `miri build`
runs the same generation, builds the wheel, and then adds to the wheel's `.dist-info`. The generator is
`features/generate/`; the paths below are under its `engine/`.

- **`parsers/`** reads the source with `ast` and never imports it. `ast_parser.py` extracts the public API (classes,
  functions, signatures, annotations). `docstring_parser.py` reads Google, NumPy, Sphinx and Epytext docstrings.
  `example_extractor.py` finds examples, and `core/deprecation_scanner.py` finds PEP 702 `@deprecated` markers.
- **`builders/`** turns that analysis into documents: `manifest_builder.py` writes `sdk-manifest.json`,
  `patterns_builder.py` writes `usage-patterns.json`, `migration_builder.py` writes `migration-guide.json`, and
  `lifecycle_builder.py` writes `lifecycle.json`.
- **`generator.py`** (`MetadataGenerator`) plans and orchestrates the run. `--dry-run` reports the same plan the
  real run executes. `generation/` holds the parts that are not orchestration, such as choosing source files,
  building API index entries and writing each file atomically.
- **`features/build/engine.py`** adds `AGENT_EXAMPLES.json` to the built wheel's `.dist-info` and keeps `RECORD`
  consistent. `miri build --attest` also writes `MIRI-CONFORMANCE.json`, a self-issued receipt that binds to the
  wheel's contents. The receipt is defined in `features/score/engine/receipt.py`, and the build scores the wheel
  through `score_wheel`, so the receipt says what `miri score` says.
- **`schemas/`** holds vendored copies of the standard's JSON Schemas. The generator and the linter validate against
  the same files.

On a fresh project these three commands run in order, and each exits 0. `miri init` leaves an existing file alone
unless you pass `--force`.

```bash
miri init
miri generate .
miri build
```

The `validate` and `check` commands run `features/validate/engine/validator.py` (`MiriValidator`) against a project directory. They check
layout, metadata files, schemas and examples before a build, and neither produces a score.

## The linter

The linter's wheel-specific code is in `src/miri_py/features/score/engine/`, and the loop that runs the checks is in
`miri_framework`. Its command, `miri score WHEEL_PATH`, scores one built wheel.

### Where the checks come from

The standard publishes one YAML definition per check. For Python wheels at 0.8.0 these are `MIRI-PY-001` to
`MIRI-PY-045`: 45 definitions, 43 of them active. `MIRI-PY-010` and `MIRI-PY-016` are withdrawn and carried as
tombstones that are never scored. Each definition fixes the check's level (MUST, SHOULD or MAY), its weight, its
severity and its violation units, and miri-py never sets any of these itself.

`miri_py.features.score.get_registry()` loads the definitions. It finds their directory through
`miri_framework.engine.families.family_source()`, which first asks the installed `miri_standard_checks` package to
verify its own content digest. The registry records the standard version and commit it loaded in `provenance`.

The number of active checks changes between releases of the standard, and the registry is the one place that knows
it:

```python
from miri_py.features.score import get_registry

registry = get_registry()
print(len(registry.active()), registry.provenance.standard_version)
```

With the 0.8.0 definitions installed this prints `43 0.8.0`.

### How a check is bound to code

Each active check has a rule file at `src/miri_py/features/score/engine/policy/rules/python-wheel/MIRI-PY-NNN.yaml`. A rule
names either a declarative operator from `miri_framework.operators` or `native` with a dotted path into
`features/score/engine/implementations/`. At 0.8.0, 41 of the 43 rules are native, and two (`MIRI-PY-008` and
`MIRI-PY-018`) use the `document.schema_valid` operator.

```yaml
check: MIRI-PY-001
rule:
  operator: native
  binding: miri_py.features.score.engine.implementations:check_wheel_structure
```

`implementations/` has one module per checklist category (`packaging`, `agent_metadata`, `examples`, `identity`,
`deprecation`, `discovery`, `execution`, `freshness`, `history`, `network`, `tiered`), re-exported through its
`__init__.py`. `features/score/engine/context.py` (`WheelContext`) is the only code that reads the wheel. A check that needs a
new fact gets a new property there and does not open the archive itself. [Adding a check](../development/adding-a-check.md)
walks through the steps.

### Running the checks

`features/score/engine/runner.py` builds the `WheelContext` and passes it to `miri_framework.engine.runner.run_checks`. By
default a run is offline and executes none of the wheel's code. Some checks need more than that:

| A check needs | Checks | Flag |
|---|---|---|
| The previous release | `009`, `030`, `034`, `043` | `--previous-release PATH` |
| To run the wheel's code | `015`, `035`, `036`, `040` | `--execute` (add `--yes` in scripts) |
| The network | `005`, `009`, `026`, `027` | `--network` |

A check whose condition does not apply to this wheel is excluded from the score. A check that applies but needs a
capability the run lacks is forfeited: the report lists it with the standard's reason, and it never counts as a pass.
`miri build --verify` looks for the newest older wheel of the same distribution in the output directory and prints
the file it compares against.

### Two scores

`miri_framework.scoring` computes both scores from the same set of outcomes.

**Conformance** is additive. Each passing check earns its weight, and the score is the earned weight as a percentage
of the weight that applied in this run; the console prints it as, for example, `94% of 48.0`. A failing MUST caps the
reported score at 74 and makes the wheel non-conforming whatever the number. The grade bands are Gold from 90 to 100
(which also needs provenance on a public index, checked by `MIRI-PY-005`), Silver from 75 to 89 and Bronze from 50 to
74. When a MUST check is forfeited the grade is UNDETERMINED, because the wheel is neither known to conform nor known
to fail. The report also states whether the wheel meets Miri Core, the 14 checks `001` to `005`, `013`, `018` to
`023`, `033` and `040` (`core_conforming` in the JSON).

**Health** grades every violation by the severity its definition assigns. The baseline method is `weighted_linear`
under a versioned profile: `balanced@1` by default, or `strict@1` and `lenient@1` with `--profile`. The three annex
methods (`exponential_decay`, `tiered_penalty` and `risk_weighted`) are available with `--method`, and the report
carries their parameters beside the score.

`miri score` exits 1 when a MUST check fails and 2 on a usage error. It exits 0 in every other case, including an
UNDETERMINED grade. A CI gate that needs a verdict reads `scores.grade` from the JSON report.

### The report

`miri_framework.reporting` assembles a `lint-report-v1` document (schema in `schemas/lint-report-v1.json`) and
renders it for the console, as JSON or as a PDF. Beside the scores the report carries a
Substance section, built by the `features/score/engine/substance*.py` modules. It measures how much of the declared API the
wheel's examples and docs teach, and where the wheel's files sit against the canonical layout. Substance never feeds
either score.

`miri score` takes exactly one wheel path. Name the file: `dist/*.whl` expands to several arguments once `dist/`
holds more than one wheel, and the command then exits 2.

```bash
miri score dist/greet_arch-0.1.0-py3-none-any.whl
miri score dist/greet_arch-0.1.0-py3-none-any.whl --format json -o report.json
```

### The older layered pipeline

`linter/validators/` holds the pipeline the checklist replaced. Its six layers (StandardWHL, ExternalTools,
MIRICompliance, QualityAssessment, BestPractices and Changelog) are named in `linter/layers.py` and blended by layer
weights in `linter/models/results.py`. `MIRILinter` in `linter/main.py` runs it, and `miri analyze-code --include-miri` is its user. The class and the
flag are deprecated in 0.12.0 and removed in 0.14.0, and the pipeline goes with them.
The layers call `linter/analyzers/`, which wrap flake8, mypy, coverage.py, radon and bandit, and the packaging
tools' wrappers (twine, pyroma, pydistcheck, check-wheel-contents) in `features/analyze/engine/integrations/`, which
`analyze-code` runs itself. Each carries on when its tool is missing. This pipeline does not decide conformance.

The `rules/` engine that came before the checklist has been removed, together with the command it backed. Any
reference to either is stale.

## miri_framework

The framework lives in `miri-framework/src/miri_framework/` and installs into the same environment as miri-py.

| Module | What it holds |
|---|---|
| `engine/` | Definition loading (`families.py`), the registry, rule files, policy and the runner |
| `operators/` | Declarative operators a rule can name in place of native code |
| `scoring/` | Conformance, Health, the annex methods and the presets |
| `reporting/` | The lint report model and the console and PDF renderers |
| `mcp/`, `consume/`, `integration/` | The engines behind `miri mcp`, `miri consume` and `miri trigger` |
| `cli/` | Shared CLI pieces, including `conformance`, `describe` and `doctor` |

The framework takes its wiring for a product from that product's `miri.yaml`. miri-py's is `src/miri_py/miri.yaml`.
It names the family (`python-wheel`), the location of the rule files and schemas, the expected active count (43) and
total weight (100), and the command that runs miri-py itself for the behavioural families. Importing
`miri_py` loads it (`_framework.py`).

The framework never imports miri-py, and `scripts/import_direction_audit.py` enforces that in CI. Several modules in
`src/miri_py/` are now re-export shims that keep older import paths working, among them `linter/scoring/`,
`mcp/server.py` and most of `features/score/engine/`. New code imports from `miri_framework`.

## Agent surfaces

**`miri mcp`** serves metadata to agents over MCP on stdio. It offers six read-only operations (list, document,
lifecycle, migration-guide, api-index and resolve) over every installed package that ships `agent-metadata/`.
`src/miri_py/features/consume/engine/provider/` finds those packages with `importlib.util.find_spec` and never imports them. The wire server
is `miri_framework.mcp.server`. `miri mcp --json` describes the surface and exits without serving.

**`miri consume PACKAGE`** runs one Consumption Map task (`--task 3.1` to `3.6`) against the metadata of an
installed package. It reports what each step established and gives the reason for every step it skipped. It resolves
no URL and executes nothing it finds.

**`miri trigger`** reads one `agent-event-v1` event (from `--event`, or from stdin when that is omitted) and writes
the response envelope as JSON. The engine is `miri_framework.integration`.

**`miri conformance`** runs one of the standard's behavioural families (`--family cli`, `surface` or `consumer`)
against miri-py's own CLI and MCP surface. With `--subject`, it runs the CLI family against another program: the
rules choose the commands they call from the program's `--describe`, and read its removed surfaces and its own
error codes from its `miri-cli.json`. Their rule files sit beside the wheel family's, under
`features/score/engine/policy/rules/<family>/`.

Each of these exits 0 in an environment where miri-py is installed:

```bash
miri mcp --json
miri consume miri_py
echo '{"schema_version":"1","kind":"dependency.version_change","phase":"before","subject":{"package":"miri_py"}}' | miri trigger
miri conformance --family cli
```

## Quality gates

`.github/workflows/ci.yml` runs on every pull request and every push to `main`:

- ruff, then pytest over `tests/` and `miri-framework/tests/` with a coverage floor of 65%.
- The dogfood step: build miri-py's own wheel, score it offline and with `--execute --yes`, and compare both reports
  with pinned results.
- mypy at or below a pinned error ceiling.
- Audits with pinned ceilings for untyped annotations, index-position literals, raw string-keyed mappings, file
  size (700 lines), unused constants and check-ID literals.
- A floor on the number of declarative rules, and the check that the framework never imports miri-py.
- `mkdocs build --strict` for this site.
- The conformance map: every behavioural family must stay at its pinned coverage.

`.github/workflows/release.yml` builds the release wheel with `miri build --attest --verify`, scores it, writes
`SHA256SUMS` and attaches the files to the GitHub release.
