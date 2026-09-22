# miri-py

The reference implementation of the [MIRI Standard](https://miri-whl.github.io) —
the tooling that makes Python wheels legible to AI agents. One CLI, `miri`,
fronts both halves: generating the metadata a package ships, and scoring any
wheel against the committee's checklist.

```bash
miri score dist/pkg-1.0.0-py3-none-any.whl   # measure any wheel
miri init && miri generate && miri build     # make your own agent-ready
```

miri-py is not published to PyPI yet — it installs from source, and the
Claude Code plugin installs alongside it. See [Install](install.md) for
all three artifacts and how to verify what you got.

## Using miri-py

Start here if you have a package to ship, a dependency to assess, or a report to
act on. Each guide walks one task end to end with real output.

| If you want to… | Read |
|---|---|
| Make a package your agents can actually use | [Make a wheel agent-ready](guides/make-a-wheel-agent-ready.md) |
| Stop a bad release from reaching the index | [Gate your release](guides/gate-your-release.md) |
| Decide whether to depend on somebody else's package | [Evaluate a dependency](guides/evaluate-a-dependency.md) |
| Understand what the report is telling you to fix | [Read the report](guides/read-the-report.md) |
| See how the pieces fit together | [Where miri-py fits](guides/where-miri-fits.md) |

The [README](https://github.com/miri-whl/miri-py#readme) is the command
reference — every command and flag, with what each one does.

## Working on miri-py

Documentation for developing the tool itself rather than using it.

- [Getting started](development/getting-started.md) — set up the development
  environment
- [Adding validation rules](development/adding-validation-rules.md)
- [Metadata location](development/miri-metadata-location.md) — where documents
  live in a wheel, and why

## Internals

- [Architecture](project/architecture.md) — how the generator and linter halves
  fit together
- [Directory structure](project/directory-structure.md)
- [Linter design](project/miri-linter-design.md)
- [Development phases](project/development-phases.md)
- [Validation preregistration](validation/kill-or-validate-preregistration.md) —
  what would falsify the approach, written down before measuring

## Where things live

| | |
|---|---|
| **The standard** | [miri-whl/miri-standard](https://github.com/miri-whl/miri-standard) — the specs, the check definitions, the governance |
| **This tool** | Generates metadata from source; scores wheels against the vendored check definitions at a pinned commit |
| **The checks** | Committee-owned. Vendored here under `src/miri_py/linter/checks/data/`, resynced with `make sync-checks`, never hand-edited |

No score is ever detached from the standard text that produced it: every report
pins the checklist version and the exact commit of the check definitions it was
scored against.
