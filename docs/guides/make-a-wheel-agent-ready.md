# Make a Wheel Agent-Ready

You maintain a Python SDK. An agent asked to use it currently has your README,
whatever it can infer from imports, and guesswork. This is the walk from that to
a wheel that carries what an agent needs, using your existing build.

You do not need to change how you build. miri-py generates metadata from your
source and injects it into the wheel your backend already produces.

## 1. See where you stand

Score the wheel you ship today. There is no point generating anything before you
know what is missing:

```bash
python -m build
miri score dist/*.whl
```

A package that never adopted the standard typically reads like this:

```text
Conformance: 21% of 48.0 (NON-CONFORMING — 11 MUST failed)
First move — 11 MUST failure(s) trace to 2 root artifact(s):
  MIRI-PY-006 — agent-metadata/ present — fixing it also clears MIRI-PY-007,
  MIRI-PY-008, MIRI-PY-018, …
```

Eleven failures, two causes. Most of the checklist is consequences of not
shipping metadata at all.

## 2. Generate the metadata

```bash
miri init        # bootstrap configuration
miri generate    # derive agent-metadata/ from your source
```

`miri generate` reads your source with an AST walk — it does not import your
package or run it. What it produces:

- **`sdk-manifest.json`** — the API index: your public surface, each entry with
  its type, module, and purpose text.
- **`usage-patterns.json`** — patterns extracted from your `examples/`
  directory. If you have no examples, this is thin, and it is supposed to be.
- **`lifecycle.json`** — support status, registry, advisory sources.
- **`api-graph.json`** — optional, relationships across the surface
  (`--include-api-graph`).

Two sections are emitted **only when your source evidences them**:
`configuration` appears when the code actually reads environment variables,
`error_handling` when it actually raises. Neither is invented, because a manifest
that claims configuration you do not have is worse than one that omits it.

## 3. Write examples that run

This is the part that takes real work, and the part that matters most — examples
are what an agent copies.

They live in `<yourpackage>/examples/*.py`, **inside the import package**. Not in
a top-level `examples/` directory, and not in the `.data` scheme: both are
spec-legal places to put files and both install *detached* from your package,
where no importing reader will find them. The layout card in the report will tell
you if you got this wrong.

**Each example is executed by the checker** as `runpy.run_path(file)` from the
extracted wheel root, with:

- no command-line arguments,
- no network,
- nothing importable but your package and the standard library.

It must exit zero. An example that needs arguments, credentials, or a running
service belongs in the docs instead — the report's What-to-do column states this
contract, so you are not guessing.

Write one per real workflow. An example that exercises five symbols in a
plausible sequence teaches more than five that each demonstrate one call.

## 4. Build with metadata embedded

```bash
miri build
```

This runs your build backend, then injects `AGENT_EXAMPLES.json` into the wheel's
dist-info and appends the matching `RECORD` entries so the archive stays
PEP 427-coherent. Metadata is regenerated at build time so the `generated_at`
stamps are fresh — stale stamps in a shipped wheel are themselves a failure.

Useful flags:

```bash
miri build --api-graph   # also ship the relationship graph
miri build --attest      # write a conformance receipt into the wheel
```

## 5. Score again, and work the list

```bash
miri score dist/*.whl
```

The structural MUSTs should now pass. What remains is substance — how much your
package actually teaches — and the report gives you that as a queue, cheapest
first:

```text
Work order — cheapest first
  1. usage-patterns.json — 1 document to regenerate
  2. docs/ — 9 doc file(s) to edit
  3. examples/ — 44 example file(s) to write
```

Work it top-down. Regenerating a document is a command; writing forty examples is
a quarter. See [Read the report](read-the-report.md) for what each row means.

## 6. Keep it from rotting

Two habits, and the second is the one people skip:

```bash
miri build --verify                              # fail the build on a MUST failure
miri build --verify --previous-release prev.whl  # also catch unrecorded changes
```

Without a previous release, the checks that detect a release which changed the
API and never said so cannot run at all. See
[Gate your release](gate-your-release.md).

## What "done" looks like

There is no finish line, and the report is honest about that: coverage targets
are provisional until the standard has enough scored wheels to calibrate them.
A reasonable stopping point is structural MUSTs passing, examples covering your
main workflows, and the gate wired into CI. Chasing a coverage percentage by
writing examples nobody would read is the failure this whole apparatus exists to
discourage.
