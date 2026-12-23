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

miri-py is not yet publicly available: it is not on PyPI, and the repository is private during incubation.

The parts of MIRI that are public today are the [standard](https://github.com/miri-whl/miri-standard) and the
`miri-standard-checks` package below. Both are enough to read the checklist and build against it. Neither gives you
the `miri` command.

### For members of the miri-whl organisation

With access to the repository, install from source:

```bash
git clone https://github.com/miri-whl/miri-py.git
cd miri-py
make setup
```

`make setup` creates the Poetry environment, installs the dependencies (including the pinned `miri-standard-checks`)
and installs the git hooks.

!!! warning "Install miri on an interpreter at least as new as the code it reads"

    miri parses your source with its own interpreter's grammar. A miri running on Python 3.11 cannot parse a
    PEP 695 `type` alias, and the modules containing one are **dropped from the manifest** with a warning on
    stderr and no entry in the results table.

    Installing with a tool that picks its own interpreter is where this goes wrong:

    ```bash
    uv tool install --python 3.13 "git+https://github.com/miri-whl/miri-py.git@v0.12.0"
    ```

    Prefer the release wheel where you can verify it. Each release attaches the wheel and a
    `SHA256SUMS` file, and a build from a git tag gives you nothing to check against:

    ```bash
    gh release download v0.12.0 --repo miri-whl/miri-py
    shasum -a 256 -c SHA256SUMS
    pip install miri_py-0.12.0-py3-none-any.whl
    ```

    Without `--python`, `uv` may choose an older interpreter than your package targets. The symptom is a
    manifest that is quietly missing whole modules, so it is worth checking stderr on a first run.

Check that it landed:

```bash
poetry run miri version    # miri 0.12.0
poetry run miri doctor     # 34 checks; System Status: HEALTHY
```

Run `miri doctor` when something behaves oddly. It reports the Python environment, the external analysis tools it can
find, and where the check definitions are being read from.

### In another repository's CI

A workflow in another repository can't read a private repository's releases with its own `GITHUB_TOKEN`. It needs a
token that can read miri-py, stored as a secret in the repository that runs miri.

1. Create a fine-grained personal access token. Set its resource owner to `miri-whl`, give it access to the
   `miri-py` repository only, and grant one permission: **Contents**, read-only. Give it an expiry date.
2. In the repository that will run miri, add the token as an Actions secret named `MIRI_TOKEN`.
3. Add a step that downloads the release wheel, checks its digest, and installs it:

```yaml
      - uses: actions/setup-python@v5
        with:
          python-version: "3.13"

      - name: Install miri
        env:
          GH_TOKEN: ${{ secrets.MIRI_TOKEN }}
          MIRI_VERSION: "0.12.0"
        run: |
          gh release download "v${MIRI_VERSION}" --repo miri-whl/miri-py \
            --pattern "miri_py-${MIRI_VERSION}-py3-none-any.whl" --pattern SHA256SUMS
          sha256sum --ignore-missing -c SHA256SUMS
          pip install "miri_py-${MIRI_VERSION}-py3-none-any.whl"
          miri --version
```

`gh` comes installed on GitHub's hosted runners. Pin `MIRI_VERSION` rather than reading the latest release, so a new
miri release can't change your build's verdict between two runs of the same commit. `--ignore-missing` lets the
check pass with only the wheel downloaded, since `SHA256SUMS` also lists the release's SBOM and advisory archive.

Keep `GH_TOKEN` set on later steps that run `miri check-update`. It reads the latest release from GitHub's API with
that token, and without one it answers `update_available: null`. miri sends the token to `api.github.com` and to no
other host.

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

miri-py does not take a version range. Its `pyproject.toml` names one file, the 0.9.0 release wheel, by URL and hash:

```toml
"miri-standard-checks @ https://github.com/miri-whl/miri-standard/releases/download/0.9.0/miri_standard_checks-0.9.0-py3-none-any.whl#sha256=a59426834bbb8771ac7a29cce33c2ba9acfb0cdd5bcc6fb29c3164d9de76a5a6",
```

The `#sha256=` fragment is the lock. The installer refuses a file whose hash differs, and the value matches
the release's `SHA256SUMS`. A definitions package is a supply-chain root: reweight one MUST to zero and every
wheel passes. A range would let that change arrive without anyone noticing.

Three things let you check what you got without trusting the host:

```bash
python -c "import miri_standard_checks as c; print(c.manifest())"
```

- **The pin.** `manifest()` carries `checks_commit_sha`, the full 40-character commit. A tag is never used because a
  tag can be moved.
- **The content hash.** `content_digest()` covers the definition files themselves. A repackage under the same version
  number does not match it.
- **The file hash.** Run `sha256sum -c SHA256SUMS` beside the wheel. The build is reproducible, and two builds of one
  tag produce identical bytes.

miri-py checks the definitions on every run. Its output ends with the standard version, the checklist version and
the commit: `MIRI Standard 0.9.0 · checklist 0.3-draft @ 20af27dd751b`. A mismatch shows up in the score.

## The Claude Code plugin

The plugin ships inside the miri-py repository. The repository is also a Claude Code marketplace.

### For members of the miri-whl organisation

Install it from your clone:

```bash
claude plugin marketplace add /path/to/miri-py
claude plugin install miri@miri
```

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
[Drive miri from an agent](guides/drive-miri-from-an-agent.md) covers it.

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
