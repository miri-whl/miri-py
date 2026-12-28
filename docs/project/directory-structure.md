# Directory structure

This page maps the repository at the depth a contributor needs to find code. [Architecture](architecture.md)
explains how the parts work together. `tests/unit/` mirrors the source tree,
and a module's tests sit at the matching path.

## Repository root

```
miri-py/
├── src/miri_py/               # the miri-py package (generator, linter, CLI)
├── miri-framework/            # miri_framework, the family-agnostic engine, with its own tests
├── tests/                     # miri-py's test suite
├── docs/                      # this site (MkDocs sources)
├── overrides/                 # MkDocs Material template override (the navigation rail)
├── scripts/                   # CI audits, fixture builders, check sync
├── make/                      # Makefile includes; `make help` lists every target
├── .github/workflows/         # ci.yml and release.yml
├── memory-bank/               # planning: active context, progress, phase plans, archive
├── standards-contribution/    # proposals and feedback sent to the standard
├── bindings/claude-code/      # the Claude Code binding of the Agent Integration Contract
├── plugins/miri/              # the Claude Code plugin (hooks, skills)
├── experiments/kill-or-validate/  # the harness for the preregistered experiment (not yet run)
├── validation-frameworks/     # the earlier real-world and agent-quality pilots
├── archive/                   # removed code kept for reference; nothing imports it
├── assets/                    # images
├── pyproject.toml             # package metadata, dependencies, tool settings
├── mkdocs.yml                 # site configuration
├── Makefile
├── CLAUDE.md
├── CONTRIBUTING.md
└── README.md
```

Build output lands in `.tmp/`, `dist/`, `site/` and `htmlcov/`, all of which are ignored by version control.

## The package: `src/miri_py/`

```
src/miri_py/
├── app/                       # the front ends
│   ├── cli.py                 # the `miri` group; registers every command
│   ├── serve.py               # `miri serve`, the producer server's entry
│   └── mcp/                   # the producer server: server.py (the one module importing the MCP SDK),
│                              # tools.py (the table of every tool), runs.py (run_status and
│                              # cancel_run), describe.py (miri_describe's document),
│                              # clientconfig.py, extra.py
├── features/                  # one package per feature (layout audit L7); each feature with
│                              # producer-server tools keeps them in its mcp.py
│   ├── analyze/               # __init__ (public API), service/ (the tools and their report), cli.py,
│   │                          # engine/ (integrations/, the packaging tools; bandit.py and radon.py, their records)
│   ├── consume/               # consume, trigger and mcp: __init__ (public API), service/ (consume,
│   │                          # trigger), cli/ (the commands, the brief's rendering), and engine/:
│   │                          # provider/, which finds installed agent-metadata without importing
│   │                          # a package, and the entry that serves it over the framework's server
│   ├── build/                 # __init__ (public API), service/ (the job and its steps),
│   │                          # engine.py (the .dist-info enhancement), cli/ (the command, its report)
│   ├── doctor/                # __init__ (public API), service.py, engine/, cli.py
│   ├── score/                 # __init__ (public API), service/ (score, --execute, the prior release),
│   │   │                      # cli/ (the command, its rendering), and engine/, the checks:
│   │   └── engine/
│   │       ├── policy/rules/  # one rule file per check, by family: python-wheel/, cli/, surface/, consumer/
│   │       ├── implementations/ # native check code, one module per checklist category
│   │       ├── probes/        # helpers that run inside a child process for --execute
│   │       ├── templates/     # the HTML template for the PDF report
│   │       ├── context*.py    # WheelContext, the single reader of the wheel, one module per layer
│   │       ├── receipt.py     # MIRI-CONFORMANCE.json, written by `miri build --attest`
│   │       ├── runner.py      # builds the context and calls the engine loop
│   │       └── substance*.py  # the report's Substance section
│   ├── generate/              # __init__ (public API), service.py, cli.py, and engine/:
│   │                          # parsers/, builders/, generation/, generator.py, api_index.py
│   ├── init/                  # __init__ (public API), service.py, engine.py (the project templates), cli.py
│   ├── validate/              # validate and check: engine/ (validator, schema loader, report), service/, cli/
│   └── meta/                  # version, changelog, check-update, conformance, --describe: service/, cli/
├── _aliases.py                # retired module paths, aliased to where they moved (until 0.14.0)
├── core/
│   │                          # shared by every feature (tests/unit/test_layout.py holds it):
│   ├── deprecations.py        # the record of retiring surfaces, read by every command
│   ├── http.py                # http_fetch and its SSRF guard (the network checks, check-update)
│   ├── lifecycle.py           # the lifecycle document's records (support status, identity)
│   ├── mcp/                   # what every feature's tools share: the workspace, the confirm
│   │                          # tokens a gated tool needs, the shared tool arguments, the
│   │                          # board of background runs (build and score_execute), and
│   │                          # origin.py, the author marker on every content block
│   ├── service.py             # ServiceError and the ProgressSink protocol every feature's service keeps
│   ├── service_bridge.py      # the CLI's half: draws progress, reports a ServiceError
│   └── wheel_path.py, wheel_filename.py, deprecation_scanner.py, version_manager.py, ...
├── linter/                    # the old layered linter: deprecated in 0.12.0, deleted in 0.14.0
│   ├── validators/            # the older layered pipeline (StandardWHL ... Changelog)
│   ├── analyzers/             # wrappers for style, typing, coverage and security tools
│   ├── models/                # layer results and the layered report
│   ├── linting/               # package detection for MIRILinter
│   ├── constants/
│   ├── scoring/               # re-export of miri_framework.scoring
│   └── main.py                # MIRILinter, used by `analyze-code --include-miri` (deprecated, gone in 0.14.0)
├── constants/                 # typed constants (no magic values)
├── schemas/                   # vendored JSON Schemas from the standard
├── templates/                 # file templates used by `miri init` and `miri generate`
├── agent-metadata/            # miri-py's own agent metadata, shipped in its wheel
├── docs/                      # docs shipped inside the wheel for agents
├── examples/                  # runnable examples shipped inside the wheel
├── assets/                    # logo used by the PDF report
└── miri.yaml                  # the framework's wiring for this product
```

Each check's definition (its ID, level, weight and severity) is not in this tree. It comes from the installed
`miri_standard_checks` package, and only the binding from a check to its code lives under `features/score/engine/policy/rules/`.
[Adding a check](../development/adding-a-check.md) covers how the two meet.

## The engine: `miri-framework/`

```
miri-framework/
├── pyproject.toml
├── src/miri_framework/
│   ├── engine/                # definition loading, registry, rules, policy, runner
│   ├── operators/             # declarative operators a rule can name
│   ├── scoring/               # Conformance, Health, annex methods, presets
│   ├── reporting/             # lint report model, console and PDF rendering
│   ├── mcp/                   # the MCP wire server behind `miri mcp`
│   ├── consume/               # the Consumption Map engine behind `miri consume`
│   ├── integration/           # agent events and triggers behind `miri trigger`
│   ├── cli/                   # shared CLI pieces: conformance, describe, doctor
│   ├── docs/                  # the framework's own shipped docs
│   ├── examples/              # the framework's own runnable examples
│   └── config.py              # reads a product's miri.yaml
└── tests/framework_suite/
    └── unit/                  # the framework's tests, run in CI with miri-py's
```

## Tests: `tests/`

```
tests/
├── unit/                      # mirrors src/miri_py/: unit/cli/, unit/core/, unit/linter/checks/, ...
├── integration/               # whole-CLI and full-pipeline tests, golden comparisons
│   └── linter/                # external-tool and changelog integration
├── fixtures/                  # wheel corpus, consumption fixtures, golden outputs
├── support/                   # shared helpers: test wheels, consumption, recorded surfaces
└── conftest.py
```

`make test-unit` runs the unit suites of both packages without the tests marked `slow`, and `make test-integration`
runs `tests/integration/`. To run one file, name it:

```bash
poetry run pytest tests/unit/linter/checks/test_ladder.py -v
```

The markers are `unit`, `integration`, `slow`, `cli` and `conformance`. A `conformance` marker names the check IDs
the test pins.

## The site: `docs/`

```
docs/
├── index.md
├── install.md
├── guides/
│   ├── index.md
│   ├── make-a-wheel-agent-ready.md
│   ├── gate-your-release.md
│   ├── evaluate-a-dependency.md
│   ├── read-the-report.md
│   └── where-miri-fits.md
├── development/
│   ├── getting-started.md
│   ├── adding-a-check.md
│   └── miri-metadata-location.md
├── project/
│   ├── architecture.md
│   └── directory-structure.md
├── validation/
│   └── kill-or-validate-preregistration.md
├── assets/                    # logo
├── javascripts/diagrams.js    # renders the Mermaid diagrams
└── stylesheets/miri.css       # the standard's design tokens mapped onto Material
```

`mkdocs.yml` sets the navigation, and `overrides/main.html` replaces Material's sidebar with a flat navigation rail.
CI builds the site with `mkdocs build --strict`.
