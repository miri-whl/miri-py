# Make a Wheel Agent-Ready

You maintain a Python SDK. An agent asked to use it has your README, whatever it can infer from imports,
and guesswork. This guide takes you from there to a wheel that carries what an agent needs, built with the
backend you already use. miri-py generates metadata from your source and injects it into the wheel your
backend produces.

The output on this page comes from `tinysdk`, a 20-line test SDK with one class (`Client`) and one example, scored
with miri-py 0.7.2 against the MIRI Standard 0.7.4 on 2026-10-31.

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
score --format json` carries the answer in `scores.core_conforming`. The field is `true` when no Core MUST failed. A
Core check this run could not assess, such as 040 without `--execute`, does not count against it.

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
- wrote `_miri.py` into the package, holding six discovery helpers such as `get_agent_metadata` and `list_examples`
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
  each class lists its methods.
- **`usage-patterns.json`**: patterns extracted from your `examples/` directory. With no examples it is thin, as it
  should be.
- **`lifecycle.json`**: support status, registry and advisory sources. Seven of the 14 Core checks read this file.
- **`README.md`**: a short guide to the directory for a human reader.

Two manifest sections appear **only when your source shows evidence for them**: `configuration` when the code reads
environment variables, and `error_handling` when it raises. tinysdk reads `TINYSDK_NAME` and raises `ValueError`, and
its manifest has both. Neither section is invented. A manifest that claims configuration you do not have is worse than
one that omits it.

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

## 4. Build with metadata embedded

Your build backend decides what goes into the wheel. Declare `agent-metadata/` and the examples as package data.
With setuptools:

```toml
[tool.setuptools.package-data]
tinysdk = ["examples/*.py", "agent-metadata/*"]
```

Without the `agent-metadata/*` entry the build still exits `0`. The wheel then ships no metadata and scores as if you
had generated nothing (tinysdk: 29% of 48.0, 10 MUST failed).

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

No MUST failed, the command exits `0`, and `scores.core_conforming` is now `true`. The verdict is UNDETERMINED, and
the standard says that is the expected answer for an offline run. Six MUST checks could not be assessed:

- **MIRI-PY-015, 036 and 040 need to run the wheel's code.** Add `--execute --yes`. That flag runs the wheel with
  your privileges. Use a disposable container for any wheel you did not write. On tinysdk all three passed, and the
  result became `91% of 58.0` with 3 MUST not assessed.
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
