# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## What this project is

`miri-py` is the Python reference implementation of the **MIRI Standard** (upstream:
[miri-whl/miri-standard](https://github.com/miri-whl/miri-standard)) — tooling that makes Python wheels
"agent-ready" by generating structured metadata (`agent-metadata/*.json`) and validating wheels against the
standard. One CLI, `miri` (entry point `miri_py.cli.main:main`), fronts both halves.

## Commands

Everything runs through Poetry and a modular Makefile (`make/*.mk`). `make help` lists all targets.

```bash
poetry install                      # setup (deps + dev group)
make test                           # unit + integration tests with coverage
make test-unit / test-integration   # one suite
poetry run pytest tests/unit/test_foo.py::test_bar -v   # single test
poetry run pytest tests -m "not slow"                   # markers: unit, integration, slow, cli (strict-markers on)
make qa-quick                       # fast quality gate: formatting, critical lint, types
make ruff-fix / black-fix           # auto-fix lint / formatting
make mypy-check                     # type checking
make miri-lint-project              # run the MIRI linter on this project itself
make miri-validate-rules            # validate rule-definition JSONs against their schema
```

Build artifacts and coverage go to `.tmp/`, not the repo root. Commits use conventional prefixes
(`feat:`, `fix:`, `docs:`).

## Architecture

Two pipelines share `src/miri_py/`:

**Generator side** (`miri init/generate/build`): `parsers/` AST-analyze source → `builders/`
(manifest/patterns/migration) produce the agent-metadata JSON → `core/` orchestrates and templates.
`src/miri_py/schemas/` holds vendored copies of the standard's JSON Schemas — the linter validates against
these same files.

**Linter side** (`miri lint`), in `src/miri_py/linter/` — two overlapping mechanisms:

1. **Layered validators** (`validators/`): a 6-layer pipeline — StandardWHL → ExternalTools →
   MIRICompliance → QualityAssessment → BestPractices → Changelog — blended into an overall score by layer
   weights in `models/results.py`. Layers 3–5 delegate to `analyzers/` + `integrations/`, which wrap external
   tools (flake8, mypy, coverage.py, radon, bandit, pip-audit, twine, pyroma, …); all integrations degrade
   gracefully when a tool is missing.
2. **Rule engine** (`rules/`): declarative rule definitions as JSON (`rules/definitions/{pep,miri,category}/`,
   codes like `PEP427-001`), executed via `rules/validators/` classes, filtered by `rules/profiles/`.
   All 16 rule definitions carry a `validator_class` and all 16 resolve (this was once a known gap; it is
   closed). The engine is legacy relative to `linter/checks/` — `miri lint` warns as much — so see the
   Phase 4.0 plan before extending this area.

**Scoring** (`linter/scoring/`): four pluggable methods (weighted linear, exponential decay, tiered penalty,
risk-weighted) with strict/balanced/lenient presets via `factory.py`.

## Current direction: Phase 4.0 (read this first for any linter/scoring work)

`memory-bank/tasks/phase-4.0/README.md` is the active plan. The upstream standard now defines 40 numbered
checks (`MIRI-PY-001`…`040`) with committee-owned per-check YAML definitions
(`standards/python/checks/` upstream) that fix severity and violation units centrally, plus a two-score model
(additive Conformance score + severity-based Health score). Key consequences for new code:

- Check identity, level, weight, and severity come from the upstream check definitions, which ship in the
  standard's own `miri_standard_checks` package (installed as a dependency; `make sync-checks` pins the
  release wheel URL and its SHA-256, and never hand-edit what it writes). Load them via
  `miri_py.linter.checks.get_registry()`, which resolves the directory through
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
- **CLI pattern**: one command per file in `cli/commands/`, `rich-click` decorators, shared context object
  carries the Rich console; all user output goes through Rich (the project treats CLI polish as a feature).
- Black at 88 columns; type hints and Google-style docstrings (Args/Returns/Raises, model Attributes) on all
  public functions and classes, tests included.
- **File size cap: ~700 lines.** Split by responsibility before crossing it (see
  `linter/checks/implementations/` — one module per checklist category, re-exported through `__init__.py` so
  external dotted paths stay stable).
