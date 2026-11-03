# Making your wheel agent-ready with miri

Your package works. An agent that installs it still has to guess: which functions are public, which
arguments they take, what a working call looks like, and what changed since the version it learned on.
MIRI is a standard for shipping those answers inside the wheel, and `miri` is the tool that generates and
scores them.

This walks the whole loop on a package that starts with nothing. Every command and number below came from a
real run; where a score is quoted, that is what the tool printed.

## Install

miri-py is not on PyPI and the repository is private. Install it from GitHub, which needs read access to
`miri-whl/miri-py` and a `git` that can authenticate as you.

```bash
pip install "git+https://github.com/miri-whl/miri-py.git@main"
```

Check it landed:

```bash
miri --version      # miri 0.7.2
miri doctor         # environment, external tools, where the checks come from
```

`miri doctor` is the first thing to run when something behaves oddly. It names the Python it found, the
optional analysis tools it can see, and the release of the standard it is scoring against.

## The loop

Four commands, in order. `init` once per project, the rest every release.

```bash
miri init .                      # scaffold the metadata and the directories it lives in
miri build --output-dir dist     # regenerate the metadata, then build the wheel
miri score dist/mypkg-1.0.0-py3-none-any.whl   # measure it against the checklist
```

### 1. Scaffold

```bash
miri init .
```

This writes the directories MIRI expects and the files it can generate for you: `examples/quickstart.py`,
`docs/api_reference.md`, `docs/troubleshooting.md`, a `_miri.py` discovery module, and a `[tool.miri]`
section in your `pyproject.toml`.

It will not overwrite files you wrote. Anything already there is reported at the end under "Left N existing
file(s) untouched", and `--force` is how you ask for the opposite. Run `miri init . --dry-run` first if you
want to see the plan before it touches anything.

### 2. Make the metadata reach the wheel

This step catches people, which is why it comes before the build.

`miri build` generates `agent-metadata/*.json` into your package directory. Whether those files end up
*inside the wheel* is your build backend's decision, and no backend ships non-Python files by default.

On a package with nothing configured, the wheel came out holding every `.py` file and none of the metadata:

```
greeter/__init__.py
greeter/examples/quickstart.py
greeter-0.1.0.dist-info/METADATA
```

`miri score` then reported `no agent-metadata/ directory` and **33% of 48.0, NON-CONFORMING, 10 MUST
failed**. The metadata had been sitting on disk the whole time.

Declare the data files. For setuptools:

```toml
[build-system]
requires = ["setuptools>=68"]
build-backend = "setuptools.build_meta"

[tool.setuptools.package-data]
greeter = [
  "agent-metadata/*.json",
  "agent-metadata/*.md",
  "docs/*.md",
  "examples/*.py",
  "templates/*",
]
```

**Add these sections; do not replace the file.** `miri init` wrote a `[tool.miri]` section and four
sub-sections into the same `pyproject.toml`. Overwriting it loses them, and `miri validate` then reports
`No MIRI configuration found in pyproject.toml`. The wheel checks do not read `[tool.miri]`, so a project
can score well and still fail `miri validate`, which is what a commit hook runs.

For Poetry (poetry-core), list the files under `[tool.poetry]`:

```toml
[tool.poetry]
include = [
  { path = "mypkg/agent-metadata/*.json", format = ["sdist", "wheel"] },
  { path = "mypkg/agent-metadata/*.md",   format = ["sdist", "wheel"] },
  { path = "mypkg/docs/*.md",             format = ["sdist", "wheel"] },
  { path = "mypkg/examples/*.py",         format = ["sdist", "wheel"] },
]
```

`format` matters. Without it Poetry includes the files in the sdist and not the wheel, and the wheel is what
gets scored. If `agent-metadata/` is gitignored, as it is when you generate it at build time, Poetry still
includes it because `include` is explicit rather than VCS-driven.

For Hatch, use `[tool.hatch.build.targets.wheel]` with a `force-include` or `artifacts` entry; `artifacts`
is the one that survives gitignore.

Same project, same commands, after adding that block: **94% of 48.0, 0 MUST failures**. One config block
moved sixty-one points, because the checks measure the wheel and nothing else.

Verify it yourself rather than trusting the score:

```bash
python -c "import zipfile,glob; print(*sorted(zipfile.ZipFile(glob.glob('dist/*.whl')[0]).namelist()), sep='\n')"
```

If `agent-metadata/` is not in that list, nothing else on this page will help.

### Scoping what the metadata describes

If part of your package is generated, you probably do not support it as a public interface. A client
generated from an OpenAPI schema is the common case: hundreds of endpoint modules beside a small
hand-written layer.

By default every module is described, so `api_index` fills with the generated half, and renaming a field
in the schema reads as a removed public interface. That fails `MIRI-PY-030`, a MUST, on a surface you
never offered.

Say what the metadata leaves out:

```toml
[tool.miri]
exclude = ["api/**", "models/**"]
```

Patterns are globs relative to the package directory. Excluded files are left out of `api_index` and of
every other generated document, so the declared surface is the one you actually support.

### 3. Build

```bash
miri build --output-dir dist
```

Regenerates the metadata and builds the wheel in one step. The regeneration is not optional: the standard
requires the metadata to be stamped at build time, and a stale `generated_at` fails its own check.

To make the build fail on a problem rather than report one:

```bash
miri build --verify
```

That exits `1` when any MUST check fails and names each one. The wheel is still written. Open it to find
out why.

### 4. Score

```bash
miri score dist/mypkg-1.0.0-py3-none-any.whl
```

`miri score` takes one wheel. A `dist/*.whl` glob works while `dist/` holds a single file and exits `2` as
soon as it holds two. Where the version is not known in advance, select exactly one:

```bash
miri score "$(find dist -name '*.whl' | sort | tail -1)"
```

Two numbers, and they answer different questions. **Conformance** is additive: the checklist weight you
earned, gated on MUSTs. **Health** is severity-graded: how bad what you failed actually is. A package can
be highly conforming and unhealthy, or the reverse. Neither number is reported alone.

Expect `UNDETERMINED` on a default run, and do not read it as a failure. Six MUST checks need capabilities a
plain run does not have:

| Needs | Checks | How to supply it |
|---|---|---|
| Running your package's code | `MIRI-PY-015`, `035`, `036`, `040` | `--execute --yes` |
| The previous release | `MIRI-PY-009`, `030`, `034`, `043` | `--previous-release prev/mypkg-0.9.0-py3-none-any.whl` |

Those are the `requirements` fields of the check definitions themselves. `MIRI-PY-041` is not among them:
it is conditional on a second release existing, which is a different thing from needing the wheel.

Until you supply both, the verdict is "no MUST failed, and six went unchecked". The report names which
six, so you can decide whether you care. `--execute` runs your package's code. Give it a disposable container when the
wheel is not yours.

## Reading the result

The terminal output scrolls away. For something to work through or hand to somebody:

```bash
miri score dist/mypkg-1.0.0-py3-none-any.whl --format html -o miri-report.html
```

One self-contained file: the verdict, every failing check with its fix, a cheapest-first work order, and a
per-artifact inventory with a "what to do" column. It needs no browser installed, so a CI runner can
produce it and upload it as a build artifact.

`--format json` is the same measurement for a script. `--format pdf` is the same report again, and needs
Chrome on the machine.

## Keeping it fixed

Once the wheel passes, the way it stops passing is a change nobody scored. Two hooks make that expensive:

```yaml
repos:
  - repo: local
    hooks:
      - id: miri-validate
        name: "MIRI: project structure and metadata schemas"
        entry: miri validate .
        language: system
        pass_filenames: false
        files: '\.(py|toml|json)$'

      - id: miri-verify-wheel
        name: "MIRI: build the wheel and fail on a MUST"
        entry: miri build --verify
        language: system
        pass_filenames: false
        always_run: true
        stages: [pre-push]
```

```bash
pre-commit install
pre-commit install --hook-type pre-push
```

The split is deliberate. `miri validate` reads your source tree and checks that the layout is right and the
metadata is schema-valid. It does **not** assess conformance, because the checks engine reads a wheel
archive and cannot run on a source tree. Only the push hook, which builds, answers the conformance
question. A green commit hook means your metadata is well-formed.

To hold a line above the MUST gate, or to set a floor:

```bash
miri score dist/mypkg-1.0.0-py3-none-any.whl --fail-on should
miri score dist/mypkg-1.0.0-py3-none-any.whl \
  --execute --yes --previous-release prev/mypkg-0.9.0-py3-none-any.whl --fail-under 95
```

`--fail-under` refuses an `UNDETERMINED` verdict, because Conformance is a percentage of what the run could
assess: with MUSTs unchecked the denominator shrinks and a thinly-measured wheel reads high. Supply the
capabilities, or pass `--allow-undetermined` and accept what the number means.

## Where you will probably land

The scaffolded project above finished at **94% of 48.0**, `UNDETERMINED`, health `99.6`, with no MUST
failures and two SHOULD checks left:

- `MIRI-PY-037` wanted a fenced Python block in `docs/api_reference.md` that parses. The scaffold's
  placeholder does not.
- `MIRI-PY-045` wanted a precomputed code index under `.dist-info/`, declared in `sdk-manifest.json`.

Both are SHOULD, worth two points and one. Neither blocks you, and the report tells you how to clear them
when you want the points.

## Getting unstuck

| Symptom | Cause |
|---|---|
| `no agent-metadata/ directory` while the files exist | the build backend is not shipping them; see step 2 |
| Verdict is `UNDETERMINED` and you expected a grade | a default run assesses neither execution nor the previous release |
| A check fails on a file you can see in the repo | it installs outside the import package, so the installed package cannot open it |
| `miri: command not found` after installing | the install went to a different interpreter; try `python -m miri_py.cli.main --version` |

`miri score` names the fix for every check it fails. When the name is not enough, the full checklist and the
reasoning behind each check live with [the standard](https://miri-whl.github.io/).

## Telling us what went wrong

This is an early release and you are among the first people outside the team to run it. Problems with the
tool are more useful to us than a clean run, so please report them.

Open an issue on `miri-whl/miri-py`, and include:

```bash
miri doctor                     # environment and where the checks came from
miri --version
miri score dist/mypkg-1.0.0-py3-none-any.whl --json > report.json
```

The JSON report is the most useful single attachment: it carries the full measurement, the checklist commit
it scored against, and the capabilities the run had.

Worth reporting even when it is not a crash:

- A check that failed and you disagree with, or whose message did not tell you what to change.
- A step on this page that did not work as written. Say which command and what it printed.
- A number that surprised you. The scores are supposed to be explicable, and one that is not is a defect
  in the report.
- Anything your build backend does that step 2 does not cover. Poetry, Hatch, PDM and Flit each declare
  data files differently, and we have only verified setuptools end to end.
