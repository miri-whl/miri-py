# Where miri-py Fits

Miri does not replace anything in the Python packaging chain. A wheel is still
built by a build backend, still uploaded to an index, still installed by pip.
Miri adds two things at opposite ends of that chain: a **gate before publishing**
and a **surface after installing**, joined by metadata that travels inside
the wheel.

The sections below show which step each obligation attaches to, what runs at each
step, and what a reader can conclude when a step passes.

## The whole chain

```mermaid
flowchart TB
  subgraph producer["PRODUCER: the package author"]
    direction TB
    src["source tree"] --> gen["miri init / generate<br/>agent-metadata/*.json"]
    gen --> build["miri build<br/>wheel + AGENT_EXAMPLES.json"]
    build --> verify{"miri build --verify"}
    verify -->|"a MUST failed"| stop["exits 1 · nothing published"]
    verify -->|"all assessed passed"| receipt["MIRI-CONFORMANCE.json<br/>bound to the wheel"]
  end

  prev[("previous release")] -.->|"the delta to explain"| verify
  receipt --> index[("package index")]

  subgraph consumer["CONSUMER: the agent, when it must call something"]
    direction TB
    install["pip install"] --> discover["discovery<br/>is there agent-metadata?"]
    discover --> read["read in task order<br/>manifest · patterns · examples"]
    read --> call["make the call"]
  end

  index --> install
```

The dotted edge is optional, and a pipeline can run without it. It is also the
edge that catches a release which removed or changed an interface and recorded
nothing about it. See [Gate your release](gate-your-release.md).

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
agent given a wheel with false metadata also produces bad calls. The standard
checks both sides for that reason.

## Where the checks attach

Each check family binds to one step, and the step tells you when the family can
run:

```mermaid
flowchart TB
  A["source tree"] -->|"MIRI-PY-004 declarative build"| B["build backend"]
  B -->|"MIRI-PY-001..003 wheel structure, metadata, version"| C["wheel"]
  C -->|"MIRI-PY-006..013 documents present, valid, coherent"| D["agent-metadata"]
  D -->|"MIRI-PY-014..017 examples exist and run"| E["executable teaching"]
  C -->|"MIRI-PY-018..027 identity, purl, SBOM, advisories"| F["provenance"]
  C -->|"MIRI-PY-028..035, 041..044 deprecation and lifecycle coherence"| G["freshness"]
  P[("previous release")] -.->|"MIRI-PY-009, 030, 034, 043 compare against it"| G
  D -->|"MIRI-SURFACE-* served over MCP"| H["query surface"]
  H -->|"MIRI-CONSUMER-* by driving the consumer"| I["agent behavior"]
```

Most freshness checks read a single wheel. Three groups behave differently from
the rest, because each needs something the wheel alone cannot supply:

- **Previous release (MIRI-PY-009, 030, 034, 043)** needs a second artifact, the
  wheel of the release before. Without one these checks are forfeited and
  never pass. MIRI-PY-034 needs two earlier releases to judge a removal. Where the linter can establish
  that no earlier release exists, the checks are excluded instead, and a first
  release can still reach Gold. miri-py also holds back MIRI-PY-041
  (`changelog.json`) until it has a previous release to compare with, or can
  confirm from the index that there is none.
- **Execution (MIRI-PY-015, 035, 036, 040)** needs to run code. A run without
  `--execute` forfeits them instead of assuming the examples work.
- **Network (MIRI-PY-005, 009, 026, 027)** needs to reach the index or the
  advisory sources. MIRI-PY-009 appears in two lists because it needs both the
  network and a previous release.

Each capability adds weight to what a run can assess, and the score always prints
its denominator for that reason. A small test package scored `90% of 48.0` offline
and `91% of 58.0` with `--execute --yes`. On google-ai-generativelanguage 0.6.15
the denominator was 48.0 offline, 55.0 with `--network`, 58.0 with
`--execute --yes` and 68.0 with all three capabilities.

## What a passing gate claims

A passing gate makes four narrow claims, and the value of the gate depends on
keeping them narrow:

- **Every MUST that could be assessed passed.**
- **The interfaces removed or changed since the previous release are named** in
  the changelog, and nothing was removed without a prior deprecation, provided a
  previous release was supplied. Removing the method `Client.from_env` from a test
  package failed MIRI-PY-030 ("removed without prior deprecation") and MIRI-PY-043
  ("no changelog entry names it").
- **The examples ran**, if execution was enabled.
- **Nothing about quality.** Whether the examples teach the right thing, whether
  the prose is clear and whether the change was wise are questions for a reviewer,
  and no check replaces one.

A wheel with a MUST that could not be assessed is graded `undetermined`. That
grade is not `non-conforming`, because no check established a failure. It is not
`conforming` either, because no check established a pass.

## The receipt, and what it is not

A wheel built with `--attest` carries `MIRI-CONFORMANCE.json` in its dist-info:
the result, the checklist commit it was scored against, what the run could see,
and a digest binding it to the wheel's own contents.

The receipt is **self-issued**. Because anyone can write a number into their own
wheel, the receipt is built to be checked before it is believed. A consumer recomputes
the digest and learns whether the claim describes this build. It reads the
checklist commit and learns whether the claim describes the current standard. It
reads the capability line and learns what the run exercised. Use the receipt for
triage across many dependencies, and re-lint the one that matters. Cryptographic
proof of _who published a wheel_ is [PEP 740](https://peps.python.org/pep-0740/)
provenance, checked by MIRI-PY-005, and the receipt makes no such claim.

## Adopting, in order

You do not need the whole chain on day one, and the useful order is not the order
of the check numbers:

1. **Generate and ship metadata.** Run `miri init`, then `miri build`. On a small
   test package, the generated `lifecycle.json` and the packaging baseline passed
   every Miri Core check that an offline run can assess. Core is the 14-check set
   the standard recommends as the first goal.
2. **Write examples that run.** They are what an agent copies, and they are the
   difference between a package an agent can use and one it can only read about.
   Run with `--execute` so they are verified and not assumed.
3. **Gate the build.** Use `--verify` in CI to stop a regression before it
   reaches the index.
4. **Feed it the previous release.** This step wakes the checks that catch an
   interface removed or changed without a changelog entry.
5. **Serve the metadata.** An MCP surface makes it answerable at the moment an
   agent needs it, and not only readable after install.

Each step is useful on its own, and none of them requires the next.
