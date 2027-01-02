# Install

MIRI has three installable parts. The one you need depends on what you are trying to do.

| If you want to… | Install |
|---|---|
| Score a wheel, or make your own agent-ready | [miri-py](#miri-py) |
| Let an agent read installed packages' metadata while you work | [the Claude Code plugin](#the-claude-code-plugin) |
| Read the standard's check definitions directly, without miri-py | [miri-standard-checks](#miri-standard-checks) |

Most people want the first two. `miri-standard-checks` installs on its own as a dependency of miri-py. You fetch it by
hand only when you are building something else against the checklist.

## miri-py

miri-py is not on PyPI. Each [GitHub release](https://github.com/miri-whl/miri-py/releases) attaches the wheel and a
`SHA256SUMS` file, and the repository is public.

### From a release

Download the wheel and the digests, check the file, and install it into the environment of the project you want to
score:

```bash
curl -fsSLO https://github.com/miri-whl/miri-py/releases/download/v0.14.2/miri_py-0.14.2-py3-none-any.whl
curl -fsSLO https://github.com/miri-whl/miri-py/releases/download/v0.14.2/SHA256SUMS
shasum -a 256 --ignore-missing -c SHA256SUMS
pip install miri_py-0.14.2-py3-none-any.whl
```

The MCP server that works on your project, `miri serve`, needs the `mcp` extra:

```bash
pip install "miri_py-0.14.2-py3-none-any.whl[mcp]"
```

Check that it landed:

```bash
miri version    # miri 0.14.2
miri doctor     # ends with "MIRI system is healthy!"
```

Run `miri doctor` when something behaves oddly. It reports the Python environment, the external analysis tools it can
find, and where the check definitions are being read from.

### From source

Clone the repository and install from source:

```bash
git clone https://github.com/miri-whl/miri-py.git
cd miri-py
make setup
```

`make setup` creates the Poetry environment, installs the dependencies (including the pinned `miri-standard-checks`)
and installs the git hooks. Run the commands through Poetry there, as in `poetry run miri version`.

!!! warning "Install miri on an interpreter at least as new as the code it reads"

    miri parses your source with its own interpreter's grammar. A miri running on Python 3.11 cannot parse a
    PEP 695 `type` alias, and the modules containing one are **dropped from the manifest** with a warning on
    stderr and no entry in the results table.

    Installing with a tool that picks its own interpreter is where this goes wrong:

    ```bash
    uv tool install --python 3.13 "git+https://github.com/miri-whl/miri-py.git@v0.14.2"
    ```

    Prefer the release wheel, because a build from a git tag gives you no digest to check against.

    Without `--python`, `uv` may choose an older interpreter than your package targets. The symptom is a
    manifest that is quietly missing whole modules, so it is worth checking stderr on a first run.

### In another repository's CI

miri-py is public, so a workflow in any repository can download a release with no token and no secret. Add a step
that downloads the release wheel, checks its digest, and installs it:

```yaml
      - uses: actions/setup-python@v5
        with:
          python-version: "3.13"

      - name: Install miri
        env:
          MIRI_VERSION: "0.14.2"
        run: |
          base="https://github.com/miri-whl/miri-py/releases/download/v${MIRI_VERSION}"
          curl -fsSLO "${base}/miri_py-${MIRI_VERSION}-py3-none-any.whl"
          curl -fsSLO "${base}/SHA256SUMS"
          sha256sum --ignore-missing -c SHA256SUMS
          pip install "miri_py-${MIRI_VERSION}-py3-none-any.whl"
          miri --version
```

Pin `MIRI_VERSION` rather than reading the latest release, so a new miri release can't change your build's verdict
between two runs of the same commit. `--ignore-missing` lets the check pass with only the wheel downloaded, since
`SHA256SUMS` also lists the release's other files.

`miri check-update` reads the latest release from GitHub's API and needs no token either. GitHub allows 60 API requests
an hour from one address without a token, and a shared runner can use them up. Set `GH_TOKEN: ${{ github.token }}` on
the steps that run it to use the workflow's own allowance. miri sends the token to `api.github.com` and to no other
host.

### Installing beside your own tools

miri is meant to live in the environment it reports on, so its runtime pins are kept loose enough to let it. It
declares `rich`, `click`, `jinja2`, `jsonschema`, `pydantic`, `pyyaml` and `packaging`, each admitting the current
major.

Two pins used to make that impossible. `pathspec` was capped below `0.12` and imported nowhere, which locked miri out
of any project whose mypy or yamllint needed a newer one; it is no longer declared. `rich` was capped below 14, which
locked it out of projects already on 14. If a resolver still refuses, `miri doctor` names the versions it found, and a
pin that keeps miri out of an environment that wants it is a bug worth reporting.

## miri-standard-checks

This data-only Python package holds the standard's check definitions and JSON Schemas. miri-py reads every rule from
this package at runtime and keeps no copy of its own. You score against the released standard, and there is no mirror
that could drift from it.

It is **not on PyPI**. The standard serves it from its own package index:

```bash
pip install \
  --index-url https://miri-whl.github.io/simple/ \
  miri-standard-checks
```

Poetry projects declare that index as an explicit source. A typosquat on PyPI then cannot answer for this name:

```toml
[[tool.poetry.source]]
name = "miri-whl"
url = "https://miri-whl.github.io/simple/"
priority = "explicit"

[tool.poetry.dependencies]
miri-standard-checks = { source = "miri-whl" }
```

Each release of the standard also carries the wheel and a `SHA256SUMS` file on its
[releases page](https://github.com/miri-whl/miri-standard/releases).

### How miri-py pins it

miri-py does not take a version range. Its `pyproject.toml` names one file, the 0.12.0 release wheel, by URL and hash:

```toml
"miri-standard-checks @ https://github.com/miri-whl/miri-standard/releases/download/0.12.0/miri_standard_checks-0.12.0-py3-none-any.whl#sha256=3a1625b0e12cdbe97d797141f77c9fe90fdbd2808b9d47adde8e298fe2e4ed89",
```

The `#sha256=` fragment is the lock. The installer refuses a file whose hash differs, and the value matches
the release's `SHA256SUMS`. A definitions package is a supply-chain root: reweight one MUST to zero and every
wheel passes. A range would let that change arrive without anyone noticing.

Three things let you check what you got without trusting the host:

```bash
python -c "import miri_standard_checks as c; print(c.manifest())"
```

- The pin. `manifest()` carries `checks_commit_sha`, the full 40-character commit. A tag is never used because a
  tag can be moved.
- The content hash. `content_digest()` covers the definition files themselves. A repackage under the same version
  number does not match it.
- The file hash. Run `sha256sum -c SHA256SUMS` beside the wheel. The build is reproducible, and two builds of one
  tag produce identical bytes.

miri-py checks the definitions on every run. Its output ends with the standard version, the checklist version and
the commit: `MIRI Standard 0.12.0 · checklist 0.3-draft @ 7cd56544548a`. A mismatch shows up in the score.

## The Claude Code plugin

The plugin ships inside the miri-py repository. The repository is also a Claude Code marketplace.

### Add it to Claude Code

```bash
claude plugin marketplace add miri-whl/miri-py
claude plugin install miri@miri
```

To try a change from a clone, give the clone's path in place of `miri-whl/miri-py`.

Confirm what the host registered:

```bash
claude plugin details miri
```

You should see two skills, two hook events and two MCP servers. Restart Claude Code afterwards, because hooks and MCP
servers are read when a session starts.

### What it adds

**An MCP server** (`miri-context`) serving the metadata of installed MIRI-ready packages: API surface, usage
patterns, lifecycle and migration guides. An agent reads the author's own description of a package instead of
inferring one from source.

**A second MCP server** (`miri-producer`) serving the project Claude Code was started in. Through it an agent scores
the project's wheel and, once you confirm each plan, generates the metadata and builds the wheel again.
[Getting started over MCP](guides/getting-started-mcp.md) walks through it.

**Two skills** telling the agent when to reach for each server: `miri-wheels` and `miri-producer`.

**Four event bindings** on Claude Code's two hook points:

| Event | Fires on |
|---|---|
| `dependency.version_change` | a proposed `pyproject.toml` edit, before it is made |
| `test.author` | a proposed test file, before it is written |
| `dependency.add` | a `pyproject.toml` edit, after it is made |
| `package.replaced` | a Bash install command, after it runs |

A binding speaks up only when the package's author flagged something about the change: a deprecation, a breaking
change, a successor in a different namespace.

The plugin needs `miri` on PATH or in the project's virtualenv. Without it every binding stays silent. It is safe to
install globally and leave enabled in projects that have never heard of MIRI.

### Removing it

```bash
claude plugin uninstall miri
claude plugin marketplace remove miri
```

The plugin installs nothing outside Claude Code's own plugin directory, and removing it leaves no binding behind.
Per-project state lives in `.generated/` in the projects themselves. Deleting those files makes the plugin
re-seed them.

## What gets written where

| Path | What | Safe to delete |
|---|---|---|
| `~/.claude/plugins/cache/miri/` | the installed plugin copy | yes, reinstall restores it |
| `<project>/.generated/dependency-snapshot.json` | each manifest's dependencies as last seen | yes, re-created on the next run |
| `<project>/.generated/install-snapshot.json` | installed versions and content digests | yes, re-created on the next run |
| `<project>/.generated/binding-ledger.json` | findings already reported, kept to avoid repeats | yes, findings may repeat once |

Nothing is written outside the project and Claude Code's plugin directory, and no artifact phones home.
