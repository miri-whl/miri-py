# Contributing to miri-py

Thanks for your interest in miri-py, the Python reference tooling for the
[MIRI Standard](https://github.com/miri-whl/miri-standard). Everyone who takes
part follows the [Code of Conduct](CODE_OF_CONDUCT.md).

## Getting started

```bash
git clone https://github.com/miri-whl/miri-py.git
cd miri-py
make setup             # Poetry environment, dependencies, git hooks
```

## Development workflow

```bash
make test-unit         # fast unit tests (run these while iterating)
make test-integration  # integration tests
make qa-quick          # formatting, critical errors, type safety
make qa-fix            # auto-fix formatting and simple lint issues
```

Before you open a pull request, run the checks that CI runs:

```bash
make qa-quick          # read its last lines: it must say "Failed: 0"
make audits            # the audit gates, at CI's thresholds
make test-ci           # every test, including the slow ones, with coverage
make docs-validate     # the MkDocs build, if you changed the docs
make website-build     # the website build, if you changed the docs or a command's help
```

CI uses Python 3.11. A newer version can hide a failure, and `make test-ci`
prints a note when yours is different.

## Code standards

- Enums over string literals for closed value sets (`StrEnum` for
  string-valued ones).
- Frozen pydantic models over bare dicts wherever the shape is known;
  `dict[str, Any]` only at system boundaries (wheel archives, index APIs,
  tool output).
- Docstrings document parameters and returns (Google-style `Args:` /
  `Returns:`), except click command docstrings, which are user-facing help
  text. Their options are documented via `help=`.
- Fail loudly. No swallowed exceptions that let a run report success it
  did not earn; skips and degradations must be visible in the output.
- Emit only evidenced values. Generators derive metadata from the
  source (AST); nothing is invented from names or conventions.

## Check implementations

The conformance checks under `src/miri_py/features/score/engine/` implement
the committee-owned definitions. Those ship in the standard's own
`miri_standard_checks` package, which `make sync-checks` pins. Propose
definition changes in the
[miri-standard](https://github.com/miri-whl/miri-standard) repository, then
sync the new release here.

## Submitting changes

1. Branch from `main`.
2. Keep commits focused; use Conventional Commits (`feat:`, `fix:`,
   `refactor:`, `docs:`, `test:`, `chore:`).
3. Run the checks listed under [Development workflow](#development-workflow).
4. Open a pull request describing what changed and why.

## Reporting issues

Report a bug or ask for a feature in
[the issues](https://github.com/miri-whl/miri-py/issues). Questions go in
[Discussions](https://github.com/miri-whl/miri-py/discussions).

Report a security problem privately, never in a public issue.
[SECURITY.md](SECURITY.md) says how.
