# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## What this project is

`miri-py` is the Python reference implementation of the **MIRI Standard** (upstream:
[miri-whl/miri-standard](https://github.com/miri-whl/miri-standard)) — tooling that makes Python wheels
"agent-ready" by generating structured metadata (`agent-metadata/*.json`) and validating wheels against the
standard. One CLI, `miri` (entry point `miri_py.app.cli:main`), fronts both halves.

## Commands

Everything runs through Poetry and a modular Makefile (`make/*.mk`). `make help` lists all targets.

```bash
poetry install                      # setup (deps + dev group)
make test                           # unit + integration tests with coverage
make test-unit / test-integration   # one suite
make test-ci                        # CI's exact test job (slow tests, parallel, random order); run before pushing
poetry run pytest tests/unit/test_foo.py::test_bar -v   # single test
poetry run pytest tests -m "not slow"                   # markers: unit, integration, slow, cli (strict-markers on)
make qa-quick                       # fast quality gate: formatting, critical lint, types
make ruff-fix / format-fix          # auto-fix lint / formatting (both ruff)
make mypy-check                     # type checking
make miri-score-project             # build this project's wheel and score it
make sync-checks                    # resync the vendored standard checks from a pinned release wheel
make audits                         # the CI audit gates, at CI's own thresholds
```

Build artifacts and coverage go to `.tmp/`, not the repo root. Commits use conventional prefixes
(`feat:`, `fix:`, `docs:`).

## Architecture

Each command lives in its feature package, `src/miri_py/features/<name>/` (`__init__.py` is its public API,
then `service`, `cli` and `engine`), and `core/` holds what every feature shares. Every feature has moved
(`docs/project/layout-audit.md`, step L7), and the old module paths stay aliased in `_aliases.py` until
0.14.0. Two pipelines share the package:

**Generator side** (`miri init/generate/build`): in `features/generate/engine/`, `parsers/` AST-analyze
source → `builders/` (manifest/patterns/migration) produce the agent-metadata JSON → `generator.py`
orchestrates. `src/miri_py/schemas/` holds vendored copies of the standard's JSON Schemas — the linter
validates against these same files.

**Linter side** (`miri score`), in `features/score/engine/`, is where conformance lives and where new work
goes. Each standard check is bound by a rule file under `policy/rules/<family>/MIRI-*.yaml`, naming either a
declarative operator or `native` with a dotted path to an implementation in `implementations/`.
`context.py` is the single reader of the wheel — add a property there rather than walking the archive in a check, because a check that re-derives
"is this inside the import package?" is how the same reachability bug shipped four times.

**`linter/validators/`** is the older layered pipeline, behind `analyze-code --include-miri`, deprecated in 0.12.0 and deleted in 0.14.0 — StandardWHL → ExternalTools → MIRICompliance →
QualityAssessment → BestPractices → Changelog — blended by layer weights in `models/results.py`. Layers 3–5
delegate to `linter/analyzers/` and to analyze's `features/analyze/engine/integrations/`, which wrap external
tools (flake8, mypy, coverage.py, radon, bandit, pip-audit, twine, pyroma, …) and degrade gracefully when one
is missing. `analyze-code` keeps the integrations when 0.14.0 deletes the rest of `linter/`.

The `rules/` engine described here until 0.7.4 is **gone**, and so is the `miri lint` command it backed
(removed in 0.7.0). Nothing imports either; if you find a reference, it is stale.

**Scoring** (`miri_framework.scoring`, in `miri-framework/src/`; `linter/scoring/` is a re-export shim until 0.14.0): four pluggable methods (weighted linear, exponential decay, tiered penalty,
risk-weighted) with strict/balanced/lenient presets via `factory.py`.

## Current direction: Phase 0.7.4 (read this first for any linter/scoring work)

`memory-bank/tasks/phase-0.7.4/README.md` is the active plan; `phase-4.0/` is the completed predecessor that
introduced the checklist model. The upstream standard defines numbered checks (`MIRI-PY-001`…`045` at 0.7.4,
43 of them active — 010 and 016 are withdrawn tombstones) with per-check YAML definitions that fix severity
and violation units centrally, plus a two-score model (additive Conformance score + severity-based Health
score). Do not hard-code that count: it moves every release, and
`miri_py.features.score.get_registry().active()` is the only thing that knows it. Key consequences for new
code:

- Check identity, level, weight, and severity come from the upstream check definitions, which ship in the
  standard's own `miri_standard_checks` package (installed as a dependency; `make sync-checks` pins the
  release wheel URL and its SHA-256, and never hand-edit what it writes). Load them via
  `miri_py.features.score.get_registry()`, which resolves the directory through
  `miri_framework.engine.families.family_source()` and carries the pinned commit in its `provenance` —
  never assign severity locally or invent finding IDs.
- `standards-contribution/` holds our proposal/feedback documents to the standard body; the maintainers'
  responses land in the upstream repo's `standards/feedback/`.

## Memory bank convention

`memory-bank/` is the project's persistent planning system (a Cursor convention this repo follows):
`projectbrief.md` → `productContext.md`/`systemPatterns.md`/`techContext.md` → `activeContext.md` →
`progress.md`, with phase plans under `memory-bank/tasks/` and completed phases in `archive/`. When you
finish significant work, update `activeContext.md` and `progress.md`; new multi-week efforts get a phase
document under `tasks/` (see existing phase docs for the format) written **before** implementation starts.

## Checking prose

Docs, guides, README files and blog posts are checked with arghos. Load the `prose-check` skill before editing any
prose (it holds the commands, the thresholds and `writing-rules.md`), `docs-site-check` before auditing or reworking
the MkDocs site, and `rewrite-to-brief` for writing or reworking a long piece against an approved brief.

## Refactoring Python

Edit, rename and delete existing Python code through Serena's symbol tools when they are available, and ask Serena
who uses a name before you change it. Load the `serena-refactor` skill first: it holds the check that Serena can find
callers, and the text search to run before deleting anything. Use grep for a quick look or a unique name, and grep,
Read and Edit for Markdown, YAML, templates and logs.

## Code conventions that are actually enforced here

- **No magic values**: string/numeric literals live as typed constants in `src/miri_py/constants/` (and
  `linter/constants/`), `SCREAMING_SNAKE_CASE` with semantic prefixes (`FIELD_*`, `ERROR_*`, `DEFAULT_*`,
  `MAX_*`), annotated `Final[...]`; fixed value sets use `StrEnum`. See `.cursor/rules/constants-governance.mdc`.
- **Minimize `Any`; real types everywhere else**: structured data is a frozen Pydantic model (or frozen
  dataclass), never a bare dict. When a consumer reads only part of a larger structure, model the slice it
  reads (`extra="allow"` when unknown fields must pass through to output, default ignore otherwise) and
  `model_validate` at the boundary. `dict[str, Any]` is legitimate only for true boundaries — wheel/metadata
  JSON, index APIs, subprocess output — and `Model | dict[...]` unions appear only at the parse point.
  See `.claude/skills/engineering-standards/docs/dict-boundaries.mdc`.
- **Result-object pattern**: operations that can fail return dataclass results (`is_compliant`, `errors`,
  `warnings`, `suggestions`) rather than raising — the CLI layer formats them.
- **CLI pattern**: one command per file in its feature's `cli` (`features/<name>/cli.py`, or `cli/` when a
  feature has several), registered in `app/cli.py`, `click` decorators, shared context object carries the
  Rich console; all user output goes through Rich (the project treats CLI polish as a feature).
- **One path for the CLI and the MCP server**: a command's work lives in its feature's `service`
  (`features/<name>/service`), which takes typed arguments, returns the `--json` payload model, raises
  `ServiceError` (from `core/service.py`), reports to a `ProgressSink`, and never prints. The command only
  renders (`core/service_bridge.py` does progress and errors). Its MCP tool, in `features/<name>/mcp.py` and
  listed in `app/mcp/tools.py`, calls the same service and returns its payload. `tests/unit/test_layers.py`
  fails if a service imports a front end, or a domain package imports a front end or a service.
- **Features**: `tests/unit/test_layout.py` tags every module with the feature it serves (`FEATURE_OF`) and
  holds the layout standard's import rules. A new module needs an entry there, and an import from one feature
  into another goes along a listed edge or is listed in `PENDING` with the step that removes it.
- Black at 88 columns; type hints and Google-style docstrings (Args/Returns/Raises, model Attributes) on all
  public functions and classes, tests included.
- **File size cap: ~700 lines.** Split by responsibility before crossing it (see
  `features/score/engine/implementations/` — one module per checklist category, re-exported through `__init__.py` so
  external dotted paths stay stable).
