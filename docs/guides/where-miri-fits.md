# Where miri-py Fits

Miri does not replace anything in the Python packaging chain. A wheel is still
built by a build backend, still uploaded to an index, still installed by pip.
Miri adds two things at opposite ends of that chain: a **gate before publishing**
and a **surface after installing**, joined by metadata that travels inside the
wheel.

This page is the map. It says which step each obligation attaches to, what runs
at each one, and what a reader can conclude when a step passes.

## The whole chain

```mermaid
flowchart TB
  subgraph producer["PRODUCER — the package author"]
    direction TB
    src["source tree"] --> gen["miri init / generate<br/>agent-metadata/*.json"]
    gen --> build["miri build<br/>wheel + AGENT_EXAMPLES.json"]
    build --> verify{"miri build --verify"}
    verify -->|"a MUST failed"| stop["exits 1 · nothing published"]
    verify -->|"all assessed passed"| receipt["MIRI-CONFORMANCE.json<br/>bound to the wheel"]
  end

  prev[("previous release")] -.->|"the delta to explain"| verify
  receipt --> index[("package index")]

  subgraph consumer["CONSUMER — the agent, when it must call something"]
    direction TB
    install["pip install"] --> discover["discovery<br/>is there agent-metadata?"]
    discover --> read["read in task order<br/>manifest · patterns · examples"]
    read --> call["make the call"]
  end

  index --> install
```

The dotted edge is the one most pipelines never wire, and it is the one that
catches a release which changed an interface and never said so. See
[Gate your release](gate-your-release.md).

## What each side owes

The two halves of the standard are not symmetrical, and conflating them is the
usual source of confusion. A producer ships documents. A consumer reads them in
a defined order. Neither obligation implies the other.

| | Producer | Consumer |
|---|---|---|
| Obligation | Ship metadata that is present, true and current | Read it in the order the task defines, and not act on what it did not read |
| Verified by | `MIRI-PY-*` checks against the wheel | `MIRI-CONSUMER-*` checks, by driving the consumer rather than inspecting it |
| Fails when | A document is absent, false or stale | The consumer guesses instead of reading, or reads out of order |
| Artifact | The wheel | The consumer's own behavior under test |

A conformant wheel consumed by a careless agent produces bad calls. A careful
agent given a lying wheel produces bad calls. Both halves are load-bearing.

## Where the checks attach

Each check family binds to one step, and knowing which step tells you when it can
possibly run:

```mermaid
flowchart TB
  A["source tree"] -->|"MIRI-PY-004 declarative build"| B["build backend"]
  B -->|"MIRI-PY-001..003 wheel structure, metadata, version"| C["wheel"]
  C -->|"MIRI-PY-006..013 documents present, valid, coherent"| D["agent-metadata"]
  D -->|"MIRI-PY-014..017 examples exist and run"| E["executable teaching"]
  C -->|"MIRI-PY-018..027 identity, purl, SBOM, advisories"| F["provenance"]
  C -->|"MIRI-PY-028..035, 041..044 vs the previous release"| G["freshness"]
  D -->|"MIRI-SURFACE-* served over MCP"| H["query surface"]
  H -->|"MIRI-CONSUMER-* driven, not inspected"| I["agent behavior"]
```

Three groups deserve calling out because they behave differently from the rest:

- **Freshness (028–035, 041–044)** needs a _second_ artifact — the previous
  release. Without one they report their condition unmet and forfeit; they do not
  pass. A pipeline that never supplies a previous wheel never runs them.
- **Execution (015, 036, 040)** needs to actually run code. A static run forfeits
  them rather than assuming the examples work.
- **Network (005, 026, 027)** needs to reach the index or the advisory sources.

This is why a score always travels with its denominator. _100% of 48_ and _100% of 57_
are the same percentage over different amounts of evidence, and the second
one ran the examples.

## What a passing gate actually claims

Worth stating narrowly, because the value of the gate is that it does not
overclaim:

- **Every MUST that could be assessed passed.** Not "the package is good".
- **The interfaces that changed since the previous release are named** in the
  changelog, and nothing was removed without a migration entry — _if_ a previous
  release was supplied.
- **The examples compile, and ran** — if execution was enabled.
- **Nothing about quality.** Whether the examples teach the right thing, whether
  the prose is clear, whether the change was wise: those are questions for a
  reviewer, and no check replaces one.

A wheel whose MUSTs could not all be assessed is graded `undetermined`, not
`conforming`. Not knowing is not the same as failing, and the standard refuses to
collapse them.

## The receipt, and what it is not

A wheel built with `--attest` carries `MIRI-CONFORMANCE.json` in its dist-info:
the result, the checklist commit it was scored against, what the run could see,
and a digest binding it to the wheel's own contents.

It is **self-issued**. Anyone can write a number into their own wheel, so the
receipt is built to be refused rather than believed: a consumer recomputes the
digest and learns whether the claim even describes this build, reads the
checklist commit and learns whether it describes the current standard, and reads
the capability line and learns what was actually exercised. Treat it as triage
across many dependencies, never as a substitute for re-linting the one that
matters. Cryptographic proof of _who published a wheel_ is
[PEP 740](https://peps.python.org/pep-0740/) provenance, checked by MIRI-PY-005,
and the receipt does not pretend to be that.

## Adopting, in order

You do not need the whole chain on day one, and the useful order is not the order
of the check numbers:

1. **Generate and ship metadata.** `miri init` then `miri build`. Most of the
   metadata core follows from having documents at all.
2. **Write examples that run.** They are what an agent copies, and they are the
   difference between a package an agent can use and one it can only read about.
   Run with `--execute` so they are verified rather than assumed.
3. **Gate the build.** `--verify` in CI, so a regression cannot reach the index.
4. **Feed it the previous release.** This is the step most projects skip, and it
   is the one that catches the silent change.
5. **Serve the metadata.** An MCP surface makes it answerable at the moment an
   agent needs it, rather than only readable after install.

Each step is useful alone. None of them requires the next.
