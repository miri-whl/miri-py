# Make a Wheel Agent-Ready

You maintain a Python SDK. An agent asked to use it has your README, whatever it can infer from imports,
and guesswork. This guide takes you from there to a wheel that carries what an agent needs, built with the
backend you already use. miri-py generates metadata from your source and injects it into the wheel your
backend produces.

The output on this page comes from `tinysdk`, a 20-line test SDK with one class (`Client`) and one example, scored
with miri-py 0.8.1 against the MIRI Standard 0.8.0 on 2026-11-04.

## The first goal: Miri Core

The standard names a 14-check subset, [Miri
Core](https://github.com/miri-whl/miri-standard/blob/main/standards/python/linter-checklist.md#conformance-profiles),
as the recommended on-ramp:

- the packaging baseline (MIRI-PY-001 to 005)
- JSON hygiene (013)
- the identity and advisory fields of `lifecycle.json` (018 to 023)
- support-status coherence (033)
- graceful degradation (040)

A package is Core-conforming when it passes every MUST in that set. Aim for Core first. The JSON report from `miri
score --format json` carries the answer in two fields. `scores.core_conforming` is `true` when no Core MUST failed, and
`scores.core_undetermined` counts the Core MUSTs this run could not assess, such as 040 without `--execute`. The
package is Core-conforming when the first is `true` and the second is `0`.

The full grade is computed over all 43 active checks. [Read the report](read-the-report.md) explains the Gold, Silver
and Bronze bands.

## 1. See where you stand

Score the wheel you ship today before you generate anything:

```bash
python -m build
miri score dist/tinysdk-1.0.0-py3-none-any.whl
```

Name the file, because `miri score` takes one wheel. A `dist/*.whl` glob stops with "Got unexpected extra argument"
(exit `2`) as soon as `dist/` holds two versions.

A package that never adopted the standard reads like this, and the command exits `1`:

```text
Conformance: 26% of 48.0 (NON-CONFORMING — 10 MUST failed)
Health:      42.8/100 via weighted_linear/balanced@1 (13 violation(s))
MUST failures — non-conforming regardless of score:
  • MIRI-PY-006 — agent-metadata/ present
  • MIRI-PY-007 — sdk-manifest.json valid
  • MIRI-PY-008 — usage-patterns.json valid
  • MIRI-PY-018 — lifecycle.json valid
  …
```

Seven of the ten failures are Core checks (018 to 023 and 033), all about `lifecycle.json`. The other three are
the generated documents. All ten trace to the missing `agent-metadata/` directory, and `scores.core_conforming`
is `false`.

## 2. Generate the metadata

Commit or stash your work first, because `miri init` edits files you own. Preview it, then run it:

```bash
miri init --dry-run
miri init                # add [tool.miri] and the discovery helpers
miri generate .          # derive agent-metadata/ from your source
```

On tinysdk, `miri init` did four things:

- added a `[tool.miri]` table to `pyproject.toml`
- wrote `_miri.py` into the package, holding the seven discovery helpers the standard names in §6.1
- appended a 10-line block to `__init__.py` that imports those helpers
- created `docs/` and `templates/` stub packages and an `examples/__init__.py`

It left the existing `examples/quickstart.py` alone and listed it under "Left 2 existing file(s) untouched". `--force`
replaces such files with templates. Two things to know:

- `--dry-run` labels `quickstart.py` and `__init__.py` as "overwrite". The real run kept the first and appended to
  the second.
- Because `__init__.py` imports the helpers, they appear in your `api_index` next to your own symbols.

`miri generate` needs the package path. Without it, it stops with "Missing argument 'PACKAGE_PATH'". It reads your
source with an AST walk and does not import or run your package. It writes into `<package>/agent-metadata/`:

- **`sdk-manifest.json`**: the API index, your public surface. Each entry has its type, module and purpose text, and
  each class lists what it defines under `key_methods`.
- **`usage-patterns.json`**: patterns extracted from your `examples/` directory. With no examples it is thin, as it
  should be.
- **`lifecycle.json`**: support status, registry and advisory sources. Seven of the 14 Core checks read this file.
- **`README.md`**: a short guide to the directory for a human reader.

Two manifest sections appear **only when your source shows evidence for them**: `configuration` when the code reads
environment variables, and `error_handling` when it raises. tinysdk reads `TINYSDK_NAME` and raises `ValueError`, and
its manifest has both. Neither section is invented. A manifest that claims configuration you do not have is worse than
one that omits it.

The manifest also records how much of your package it covers. miri-py keeps your CLI, your tests and the directories
the standard asks you to ship as data out of `api_index`, so it sets `surface_coverage` to `declared` and lists what
it left out:

```json
"surface_coverage": "declared",
"surface_scope": { "exclude": ["docs/*", "examples/*", "templates/*"] }
```

A reader who cannot find a name in your index can now tell "this package has no such symbol" from "the index does not
describe that part". Add your own patterns under `[tool.miri] exclude` when you want a narrower index still. A
generated client layer is the usual case: hundreds of endpoint modules flood `api_index` and bury the hand-written
surface beside them. Leave `surface_coverage` out and the standard reads your index as covering everything, which
`MIRI-PY-036` then checks against your source in both directions.

## 3. Write examples that run

Examples are what an agent copies. Writing them is the part that takes real work.

They live in `<yourpackage>/examples/*.py`, **inside the import package**. A top-level `examples/` directory and the
`.data` scheme are both legal places for files in a wheel. Both install detached from your package, and an importing
reader will not find them there. The layout card in the report tells you if you got this wrong.

The standard's contract is MIRI-PY-015 (Examples runnable): every example exits zero in a clean virtual environment
holding only the built wheel and its declared dependencies, and every API name it calls resolves in `api_index`.
External credentials are the one exception.

miri-py checks this only when you pass `--execute`. It then runs each example in a child process of its own
interpreter, with the extracted wheel first on `sys.path`, no command-line arguments, and with outbound
connections blocked. An example whose source mentions `API_KEY`, `TOKEN`, `SECRET`, `PASSWORD` or
`CREDENTIAL`, in any case, is compiled and not run. miri-py's interpreter can see more installed packages than
the standard's clean environment. Write each example so it imports only your package, the standard library and
your declared dependencies. An example that needs arguments or a running service belongs in the docs. The
report's What-to-do column restates the contract.

Write one example per real workflow. An example that exercises five symbols in a plausible sequence teaches more than
five that each demonstrate one call.

### Say which example comes first

An example's docstring can declare labels that travel into
`usage-patterns.json`. `Complexity:` places it on a learning path, and `Order:` places it among the examples
of equal complexity on that path, lower first:

```python
"""First typed call: build a client and read a page of devices.

Complexity: beginner
Order: 0
"""
```

Declare `Order:` on the few examples whose sequence matters and leave it off the rest. An example that declares
none sorts after every equal-complexity example that declares one, so the many that say nothing cannot displace
the few that do. An absent order is not zero, and a value that is not a whole number is read as absent rather
than as zero, because a typo at the front of a beginner path is worse than no claim at all.

Without `Order:`, examples of one complexity are published in sorted path order, which is stable across machines
but says nothing about what to read first. The field arrived in the standard at 0.9.0, after our generator was
found ordering learning paths by whatever the directory walk handed over.

## 4. Build with metadata embedded

Your build backend decides what goes into the wheel. Declare `agent-metadata/` and the examples as package data.
With setuptools:

```toml
[tool.setuptools.package-data]
tinysdk = ["examples/*.py", "agent-metadata/*"]
```

Without the `agent-metadata/*` entry the build warns that the wheel has no metadata in it, and still exits `0`. That
wheel scores as if you had generated nothing (tinysdk: 29% of 48.0, 10 MUST failed).

With Poetry (poetry-core), list the files under `[tool.poetry]`:

```toml
[tool.poetry]
include = [
  { path = "tinysdk/agent-metadata/*.json", format = ["sdist", "wheel"] },
  { path = "tinysdk/agent-metadata/*.md",   format = ["sdist", "wheel"] },
  { path = "tinysdk/docs/**/*.md",          format = ["sdist", "wheel"] },
  { path = "tinysdk/examples/**/*.py",      format = ["sdist", "wheel"] },
]
```

Three things about this form, all reported by producers who hit them.

`format` is not optional. Without it Poetry puts the files in the sdist and not the wheel, and the wheel is what gets
scored. It also makes `include` explicit rather than VCS-driven, which is why it works when `agent-metadata/` is
gitignored, as it is when you generate at build time. The same applies to `_miri.py`: gitignore that and a VCS-driven
include drops it from the wheel, which fails MIRI-PY-036.

Use `**` for anything you group into subdirectories. Poetry's `*` does not cross a directory separator, so
`examples/*.py` takes the top level and leaves `examples/packets/packet_example.py` behind. This only matters when the
directory is gitignored, which is the case this form exists for: with the files tracked, `packages` already carries
every `.py` under the import package and the `include` entry changes nothing. We measured it both ways on
poetry-core 1.9 with `examples/` gitignored, and `**/*.py` takes both levels, so one entry is enough.

Avoid routing the files through `to = "<pkg>.data/data"`. That Poetry idiom produces a top-level `<pkg>.data/`
directory, which is not PEP 427's `<dist>-<version>.data`, so the files install outside the import package and MIRI
cannot reach them. Your docs and examples then read as absent however carefully you listed them.

For Hatch, use `[tool.hatch.build.targets.wheel]` with an `artifacts` entry; `artifacts` is the one that survives
gitignore. PDM and Flit we have not verified, and the layout card in the report will tell you if the files landed
somewhere a reader cannot follow.

Then build:

```bash
miri build
```

This regenerates the metadata and runs your build backend. It then injects `AGENT_EXAMPLES.json` into the
wheel's dist-info and appends the matching `RECORD` entries, and the archive stays PEP 427-coherent.
Regenerating at build time keeps the `generated_at` stamps fresh. A stale stamp in a shipped wheel fails
MIRI-PY-011 (Build-time generation).

To write a conformance receipt into the wheel as well:

```bash
miri build --attest
```

## 5. Score again, and work the list

```bash
miri score dist/tinysdk-1.0.0-py3-none-any.whl
```

```text
Conformance: 90% of 48.0 (UNDETERMINED — 6 MUST not assessed)
Health:      98.8/100 via weighted_linear/balanced@1 (3 violation(s))
Forfeited (skipped): 10 check(s)
```

No MUST failed, the command exits `0`, and `scores.core_conforming` is now `true`, with `scores.core_undetermined` at
`1` for MIRI-PY-040. The verdict is UNDETERMINED, and the standard says that is the expected answer for an offline
run. Six MUST checks could not be assessed:

- **MIRI-PY-015, 036 and 040 need to run the wheel's code.** Add `--execute --yes`. That flag runs the wheel with
  your privileges. Use a disposable container for any wheel you did not write. On tinysdk all three passed, and the
  result became `91% of 58.0` with 3 MUST not assessed.

    If your package has dependencies, add them to the run or these three forfeit rather than pass. `--execute`
    runs your examples in a child of miri's own interpreter, so your `Requires-Dist` packages are importable
    only when miri's environment happens to carry them. The report says so, as `not_implemented`, rather than
    blaming your wheel. One way to give it both:

    ```bash
    uvx --python 3.13 --from ./miri_py-0.8.3-py3-none-any.whl \
      --with ./dist/tinysdk-1.0.0-py3-none-any.whl \
      miri score dist/tinysdk-1.0.0-py3-none-any.whl --execute --yes
    ```

    `--from` takes the miri wheel you installed from, because miri-py is not on PyPI during incubation. The
    `--python` matters for the reason [install](../install.md) gives: miri parses your source with its own
    interpreter's grammar, so one older than your code drops modules from the manifest.

    A producer scoring a 1,350-module SDK found a plain `--execute` forfeiting MIRI-PY-015 for this reason, which
    reads as a capability gap and is in fact a missing install.
- **MIRI-PY-030, 041 and 043 need the previous release.** A first release has none to give. miri-py cannot tell a
  first release from a previous wheel it was not handed, and these three stay unassessed until your second release.
  [Gate your release](gate-your-release.md) covers that release.

Below the scores, the report gives the remaining work as a queue, cheapest first:

```text
Work order — cheapest first
  1. examples/ — 1 example file(s) to write
  2. usage-patterns.json — 1 document to regenerate
  3. api-graph.json — 1 document to generate
  4. MIRI-CONFORMANCE.json — 1 rebuild with miri build --attest
```

Work it from the top. Row 3 can be skipped: the standard withdrew `api-graph.json` in 0.7.3. Regenerating a document
is a command, and writing forty examples is a quarter's work. [Read the report](read-the-report.md) explains each row.

## 6. Keep it from rotting

Wire the gate into your build:

```bash
miri build --verify                              # fail the build on a MUST failure
miri build --verify --previous-release prev.whl  # also catch unrecorded API changes
```

Without `--previous-release`, `--verify` looks in the output directory for the newest older wheel of the
same package. It prints the one it uses (`Comparing against tinysdk-1.0.0-py3-none-any.whl`). With no
previous wheel at all, the checks that catch an API change the changelog never mentions cannot run. See
[Gate your release](gate-your-release.md).

## What "done" looks like

The coverage targets are provisional until the standard has enough scored wheels to calibrate them. The report's
footer says when the coverage floors activate (at 25 scored wheels from 10 publishers). A reasonable stopping point is
a Core-conforming wheel with no MUST failures, examples that cover your main workflows, and the gate wired into CI.
From there the grade bands in [Read the report](read-the-report.md) show where you stand. Writing examples nobody
would read in order to raise a coverage percentage defeats the purpose of the whole exercise.
