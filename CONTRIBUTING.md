# Contributing to miri-py

Thanks for your interest in miri-py, the Python reference tooling for the
[MIRI Standard](https://github.com/miri-whl/miri-standard).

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

The full check set that CI runs is `make ci`.

## Code standards

- **Enums over string literals** for closed value sets (`StrEnum` for
  string-valued ones).
- **Frozen pydantic models over bare dicts** wherever the shape is known;
  `dict[str, Any]` only at system boundaries (wheel archives, index APIs,
  tool output).
- **Docstrings document parameters and returns** (Google-style `Args:` /
  `Returns:`), except click command docstrings, which are user-facing help
  text — their options are documented via `help=`.
- **Fail loudly.** No swallowed exceptions that let a run report success it
  did not earn; skips and degradations must be visible in the output.
- **Emit only evidenced values.** Generators derive metadata from the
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
3. Make sure `make ci` passes.
4. Open a pull request describing what changed and why.

## Reporting issues

File issues at https://github.com/miri-whl/miri-py/issues. For suspected
security problems in the linter's execution or network paths, please say so
in the issue title.
