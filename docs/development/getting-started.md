# Getting started

This page sets up a working copy of miri-py for development. Anyone can clone the repository from GitHub.

## Prerequisites

- Python 3.11 or newer. `pyproject.toml` declares `requires-python = ">=3.11"`, and CI runs 3.11.
- Poetry 2.x. Every command below runs through `poetry run`. Poetry 2 no longer ships `poetry shell`.
- Git and Make.

## Set up

```bash
git clone https://github.com/miri-whl/miri-py.git
cd miri-py
make setup
```

`make setup` runs `scripts/setup/setup_dev_environment.sh`. The script configures Poetry to keep the virtual
environment in `.venv/`, runs `poetry install` (the dev, docs and server groups are installed by default), installs
the pre-commit hooks and runs them once over the tree. To do the same by hand:

```bash
poetry config virtualenvs.in-project true
poetry install
poetry run pre-commit install
```

Check the result with `make setup-check`, which confirms Poetry, `.venv/`, the `miri_py` import and the `miri` CLI.
Then try the CLI:

```bash
poetry run miri --help
```

## Set up Serena (optional)

[Serena](https://github.com/oraios/serena) lets Claude Code find, edit and rename Python by symbol. The repository
ships its settings, two Claude Code hooks and a skill that uses it. The hooks stay off until you run the setup, so
you can skip this section. It needs [uv](https://docs.astral.sh/uv/).

```bash
uv tool install -p 3.13 serena-agent
serena init
claude mcp add --scope user serena -- serena start-mcp-server --context claude-code --project-from-cwd
make serena-setup
```

`make serena-setup` trusts this checkout in Serena's settings, checks that Serena finds a known caller, and turns
the hooks on. A Serena that is already running keeps its old settings, so restart it: in VS Code or Cursor, run
`Developer: Reload Window`; in a terminal, quit Claude Code and start it again. To turn the hooks off, delete `.serena/enabled`.
[Set up Serena](../house-rules/serena/index.md) explains each step.

## Run the tests

```bash
make test-unit          # tests/unit and miri-framework/tests, excluding tests marked slow
make test-integration   # tests/integration, with coverage
make test               # both of the above
make test-ci            # CI's test job as CI runs it: fixture wheels, slow tests, in parallel and random order (about 3 minutes)
make test-coverage      # everything under tests/, with an 80% coverage floor
make test-watch         # re-run on change (pytest-watch)
poetry run pytest tests/unit/cli/test_init.py -v        # one file
poetry run pytest tests -m "not slow"                   # by marker: unit, integration, slow, cli
```

With `--strict-markers` set in `pyproject.toml`, a test that uses an undeclared marker fails collection. Coverage output goes to `.tmp/`.

## Check quality

```bash
make qa-quick     # formatting, critical lint and type checks in one summary
make ruff-check   # ruff over src/ and tests/, with statistics
make ruff-fix     # apply ruff's automatic fixes
make mypy-check   # mypy over src/
make audits       # the audit gates CI runs, at CI's own ceilings
```

`make qa-quick` takes several minutes on a full tree. CI holds mypy to a pinned error ceiling that may only fall; the
pre-commit hook for mypy stays off until that ceiling reaches zero.

## Pre-commit hooks

`.pre-commit-config.yaml` defines these hooks:

| Hook | What it runs |
|---|---|
| `ruff-format` | `ruff format src/` |
| `ruff-check` | `ruff check --fix` over `src/`, with a list of ignored rules |
| `ruff-format-agent` | `ruff format` inside `validation-frameworks/agent-code-quality/` |
| `ruff-check-agent` | `ruff check --fix` inside `validation-frameworks/agent-code-quality/` |
| `pytest-fast` | `pytest tests/unit -m "not slow"` without coverage |

Run them over every file with `make setup-test-hooks`.

## Build the docs

The docs toolchain comes with `poetry install`. Serve the site locally:

```bash
poetry run mkdocs serve --dev-addr=127.0.0.1:8000
poetry run mkdocs build --strict -d .tmp/site
```

The strict build fails on any broken internal link.

## Where things live

```text
miri-py/
├── src/miri_py/
│   ├── app/              # the miri group (cli.py) and miri serve; commands live in features/
│   ├── core/             # generation, validation and templating
│   ├── parsers/          # AST analysis of source
│   ├── builders/         # the agent-metadata documents
│   ├── linter/           # miri score: checks/, validators/, analyzers/, integrations/
│   ├── mcp/              # the MCP context provider behind miri mcp
│   ├── consume/          # re-exports miri_framework.consume (miri consume)
│   ├── integration/      # re-exports miri_framework.integration (miri trigger)
│   ├── schemas/          # vendored copies of the standard's JSON Schemas
│   ├── constants/        # typed constants (no literals in code)
│   └── agent-metadata/   # miri-py's own metadata
├── miri-framework/       # the check engine, scoring and reporting, with its own tests
├── tests/                # unit/ and integration/
├── scripts/              # sync_checks.py, the audits, QA tooling
├── make/                 # the Makefile modules
├── docs/                 # this site
└── memory-bank/          # plans and project context
```

[Architecture](../project/architecture.md) describes how the two pipelines fit together.

## Add a CLI command

A new command lives in its feature's `cli` module (`src/miri_py/features/<name>/cli.py`), uses `click`
decorators, and prints through the Rich console on the shared context object. Register it with
`miri.add_command(...)` in `register_commands()` in `src/miri_py/app/cli.py`. Put its strings in `src/miri_py/constants/cli.py` as typed
`Final` constants, and add tests under `tests/unit/cli/`.

To add a conformance check instead, see [Adding a check](adding-a-check.md).

## Conventions

- Ruff formats and lints at 88 columns, targeting Python 3.11.
- Public functions and classes carry type hints and Google-style docstrings (Args, Returns, Raises), tests included.
- Structured data is a frozen Pydantic model or frozen dataclass; a bare `dict` belongs only at a parse boundary.
- Files stay under about 700 lines; `make audits` enforces the cap.
- Commit messages use conventional prefixes: `feat:`, `fix:`, `docs:`, `test:`, `refactor:`.

`CLAUDE.md` at the repository root holds the full list.
