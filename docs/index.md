# miri-py

miri-py is the reference implementation of the [MIRI Standard](https://miri-whl.github.io), the standard that makes
Python wheels legible to AI agents. One CLI, `miri`, does two jobs: it generates the metadata a package ships, and it
scores any wheel against the standard's checklist. It is for maintainers who want agents to use their SDK correctly,
and for anyone deciding whether to depend on somebody else's wheel.

miri-py is not yet publicly available: it is not on PyPI, and the repository is private during incubation. See
[Install](install.md) for what is public today and how to verify it.

```bash
miri score dist/pkg-1.0.0-py3-none-any.whl     # measure any wheel
miri init && miri generate . && miri build     # make your own agent-ready
```

## Using miri-py

Start here if you have a package to ship, a dependency to assess, or a report to act on. Each guide walks one task end
to end with real output.

| If you want to… | Read |
|---|---|
| Make a package your agents can use | [Make a wheel agent-ready](guides/make-a-wheel-agent-ready.md) |
| Stop a bad release from reaching the index | [Gate your release](guides/gate-your-release.md) |
| Decide whether to depend on somebody else's package | [Evaluate a dependency](guides/evaluate-a-dependency.md) |
| Read an installed package as an agent would | [Read an installed package](guides/read-an-installed-package.md) |
| Let an agent score and build your project for you | [Drive miri from an agent](guides/drive-miri-from-an-agent.md) |
| Understand what the report is telling you to fix | [Read the report](guides/read-the-report.md) |
| See how the pieces fit together | [Where miri-py fits](guides/where-miri-fits.md) |

`miri --help` lists every command. `miri <command> --help` gives that command's flags and examples.

## Working on miri-py

These pages cover developing the tool itself. The repository is private during incubation, and contributor access is
by invitation.

- [Getting started](development/getting-started.md): set up the development environment
- [Adding a check](development/adding-a-check.md)
- [Metadata location](development/miri-metadata-location.md): where documents live in a wheel, and why

## Internals

- [Architecture](project/architecture.md): how the generator and linter halves fit together
- [Directory structure](project/directory-structure.md)
- [Validation preregistration](validation/kill-or-validate-preregistration.md): a draft protocol for what would
  falsify the approach, written down before measuring

## Where things live

| | |
|---|---|
| **The standard** | [miri-whl/miri-standard](https://github.com/miri-whl/miri-standard): the specifications, the check definitions and the governance |
| **This tool** | Generates metadata from source, and scores wheels against the standard's check definitions at a pinned release |
| **The checks** | Owned by the standard. miri-py reads them at runtime from the pinned `miri-standard-checks` wheel and never edits them |

Every report names the checklist version and the exact commit of the check definitions it was scored against.
