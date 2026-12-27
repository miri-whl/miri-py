<img src="../assets/miri-red.png" alt="miri" width="120">

# The MIRI families: what each one judges, and when it runs

**Status: a description of today and a plan for the rest.** Measured on December 20, 2026, on miri-py
`d27d5f7` (version 0.12.0). The standard was read at `20af27d` (0.9.0), the commit miri-py's checks
package pins. Each count below comes from running a command. Anything that doesn't run yet is marked
*proposed* or *planned*. A [PDF](miri-families.pdf) of this page has the same content and figures.

miri judges software against the MIRI Standard. The standard groups its checks into families. A family
judges one kind of thing that a project ships. The families don't depend on each other. A project runs
the ones that match what it ships, and no family requires another.

This paper is for the miri owner and for the MIRI standard team. It explains what each family is for and
what it checks, and it shows which families run on four kinds of project. It also says which of this
works today and which is still planned.

## Contents

- [1. Summary](#1-summary)
- [2. The families](#2-the-families)
- [3. Which families apply to a project](#3-which-families-apply-to-a-project)
- [4. The four scenarios](#4-the-four-scenarios)
- [5. One verdict for a product that ships several things](#5-one-verdict-for-a-product-that-ships-several-things)
- [6. The lifecycle](#6-the-lifecycle)
- [7. Today and planned](#7-today-and-planned)
- [8. Languages and repositories](#8-languages-and-repositories)
- [9. What we ask of the standard](#9-what-we-ask-of-the-standard)
- [Sources](#sources)

## 1. Summary

1. **MIRI-PY** judges a Python wheel. It is the only family tied to one language.
2. **MIRI-CLI** judges any command-line program, in any language, whether or not it also ships as a wheel.
3. **MIRI-MCP**, a proposed family, would judge any MCP server in any language. A server with no CLI is
   judged fully.
4. **MIRI-SURFACE** judges a discovery server, the program that answers an agent's questions about
   installed packages' metadata. It checks what the server answers, while MIRI-MCP would check how a server
   behaves. A discovery server is judged by both.
5. What a project ships decides which families run. A library runs MIRI-PY alone. A product with a CLI and
   an MCP server runs MIRI-CLI and MIRI-MCP, plus MIRI-PY if it also ships a wheel.
6. Today, `miri score` judges any wheel. The CLI and SURFACE families run only against miri itself, and
   nothing yet checks an MCP server's behaviour.
7. All of these families live in miri-py, which can judge a CLI or a server written in any language.

## 2. The families

Each family takes a different subject. MIRI-PY reads a file, while the other three families start a
program and talk to it. Figure 1 shows each family with the subject miri takes for it.

![Four rows. A Python wheel goes to MIRI-PY, 43 checks with 31 MUST, Python only, whose subject is a .whl file. A command-line program in any language goes to MIRI-CLI, 43 checks with 36 MUST, whose subject is the program's argv. An MCP server goes to the proposed MIRI-MCP, 11 checks, whose subject is a launch command or URL. A discovery server goes to MIRI-SURFACE, 18 checks all MUST, whose subject is its launch command](miri-families/1-families.svg)

*Figure 1. The families, their checks at 0.9.0, and the subject each one takes.*

### MIRI-PY: the wheel

MIRI-PY asks whether a wheel carries what an agent needs to use the package: the `agent-metadata/`
documents, runnable examples, identity, security metadata and deprecation records. Its checks fall into six
categories, from the packaging baseline to deprecation coherence, and 15 of the 43 are conditional.

MIRI-PY is also the one family where miri writes as well as judges. `miri init`, `miri generate` and `miri
build` produce the metadata that MIRI-PY then reads (section 6).

The family was written for a library that agents import. A tool that people and agents drive through a CLI
or a server has no import API, and it fails five MUSTs that only make sense for a library:

- 007 and 008, the SDK manifest and the usage patterns;
- 014, a quickstart;
- 015 and 036, runnable examples and discovery checked against the manifest.

To fix this, proposal miri-standard#31 lets a wheel declare `"artifact_kind": "tool"` in its
`lifecycle.json`. Those five checks then become conditional on a library.

### MIRI-CLI: any command-line program

MIRI-CLI asks whether an agent can drive a command line safely and keep it current. Its 43 checks cover
baseline conventions, machine output, identity and introspection, updates and changelog, deprecation
coherence and safety. Most of these checks run the program with flags the standard names, such as
`--help`, `--version`, `--describe` and `--json`, and read what comes back.

The CLI spec is written for any language. Its identity check, MIRI-CLI-016, asks for the purl type of the
real distribution channel: `pkg:npm`, `pkg:pypi`, `pkg:cargo`, `pkg:golang`, or `pkg:generic` for a
direct binary download. The same spec covers private and internal CLIs in the same structure as public
ones (its section 8). The standard's Rust and Go folders plan "CLI conformance profiles" as well. Each
profile says how a Rust-built or Go-built CLI meets this same spec. The profiles help a CLI pass MIRI-CLI
and add no family of their own.

### MIRI-MCP: any MCP server (proposed)

No family checks how an MCP server behaves today. Proposal miri-standard#33 adds MIRI-MCP to check what
an agent relies on when it drives a server, and the owner has decided that miri builds it. The family
leaves the base protocol to the MCP SDKs and the MCP Inspector. Its 11 proposed checks come in two levels:

- Level 1 applies to every server. It asks for annotations on every tool, a read-only tool that changes
  nothing, and an `outputSchema` that each structured result validates against. Paths and symlinks stay
  inside the workspace, untrusted text is marked as untrusted, and errors carry the standard's codes.
  Over HTTP, the server checks `Host` and `Origin`, and it needs a token off loopback.
- Level 2 applies to servers with gated tools. A gated tool runs only with a token from its plan tool. The
  token is single-use, expires and is bound to the call's arguments. A long run can be polled and
  cancelled. These checks are conditional: a read-only server leaves them out of its score.

MIRI-MCP stands on its own, so a server written in TypeScript with no CLI is judged on every check
that applies to it. Only one check, number 2 in the proposal, compares each tool's annotations with its CLI twin's
`--describe` marks. That check is conditional on the product also shipping a CLI, and a server without one
leaves it out of the score.

The family's checks call plan tools and free tools only. A gated tool may spend money on a model, and
that is why a check never calls one with a token.

### MIRI-SURFACE: what a discovery server answers

The consumption standard defines a discovery contract: eight read-only operations an agent uses to read
the MIRI metadata of installed packages. The contract's first binding is MCP. A *surface* is any program
that answers those operations, such as `miri mcp`. MIRI-SURFACE's 18 checks cover the envelope, absence and errors,
boundaries, bounded answers, provenance and the binding. Most of them check that the surface does *not*
do something: execute the package it describes, fetch what the metadata points at, or repair a document
it couldn't parse.

MIRI-SURFACE judges content: what each operation must answer. MIRI-MCP would judge behaviour: the labels,
gates, schemas and confinement of any server. A discovery server is also an MCP server. Both families
judge it, and their checks don't overlap.

The consumption standard also has a fifth family, MIRI-CONSUMER. Its 18 checks judge a program that
reads MIRI metadata on an agent's behalf, by driving that program against fixtures. Among the projects in
this paper only miri has such a program (`miri consume`), and the scenarios below leave this family out.

## 3. Which families apply to a project

Figure 2 shows which families run on the four kinds of project in section 4.

![A matrix of four scenarios against four families. A wheel only, such as Patitur's libraries, runs MIRI-PY as a library. A CLI only, such as a Go or Rust binary, runs MIRI-CLI. An MCP server only runs MIRI-MCP on its own. A CLI and a server, such as miri, arghos and wayfinder, runs MIRI-PY as a tool, MIRI-CLI, MIRI-MCP with the cross-check, and MIRI-SURFACE for miri's discovery server only](miri-families/2-scenarios.svg)

*Figure 2. Four kinds of project, and the families that run on each. Blue marks a proposal.*

Behind the figure is one rule for every project. Look at what it ships, and run the family for each thing:

| If the project ships | Run | As |
|---|---|---|
| A Python wheel that agents import | MIRI-PY | a library, the default |
| A Python wheel that installs a CLI or a server | MIRI-PY | a tool, once miri-standard#31 is accepted |
| A command-line program, in any language | MIRI-CLI | the program's argv |
| An MCP server, in any language | MIRI-MCP (proposed) | its launch command or URL |
| A server that answers the discovery contract | MIRI-SURFACE, as well as MIRI-MCP | its launch command |
| A program that reads MIRI metadata for an agent | MIRI-CONSUMER | its launch command |

A family never runs because another one did.

## 4. The four scenarios

Each scenario lists what the project ships, the families that run on it and the subject each family
takes. It then gives the commands and says when in the project's life each one runs. A command miri
doesn't have yet is marked *proposed*.

### Scenario 1: a wheel only

**What ships:** a Python library as a wheel. Patitur's projects are libraries of this kind. They have no CLI
and no MCP server. Only MIRI-PY applies to them, and it judges them as libraries.

**Subject:** the built `.whl` file. This works today.

```bash
miri build                                    # writes agent-metadata/ into the wheel
miri score dist/pkg-1.2.0-py3-none-any.whl    # exits 1 on a MUST failure
miri score dist/pkg-1.2.0-py3-none-any.whl --format html -o .tmp/miri.html
```

**When:** in the dev loop, after a local build. In CI, the same `miri score` runs on the built wheel and
fails the job on a MUST failure, which is what `--fail-on must`, the default, means. At release, the same command
adds `--previous-release` with the last released wheel, and `--network` to check declared URLs and
attestations. `--execute --yes` runs the wheel's examples and belongs in a throwaway container.

### Scenario 2: a CLI only

**What ships:** a command-line program with no MCP server, such as a Go or Rust binary or an npm package.
Only MIRI-CLI applies. If the CLI ships as a Python wheel, that wheel also gets MIRI-PY, as a tool.

**Subject:** the program's argv. miri starts the program and reads its `--describe`, its `--json`
output and its error envelope, none of which depends on the program's language. For the few details
`--describe` can't give, miri reads a small standalone file, `miri-cli.json`. That file is never
`pyproject.toml`, which only Python projects have.

```bash
miri conformance --family cli --subject ./target/release/mytool --json    # J3 (#82)
```

**When:** in the dev loop, against the binary you just built. In CI, the same command runs after the
build step and fails the job on a MUST failure. At release, five CLI checks (030, 033, 035, 036 and 037) diff the previous release's
`--describe` against the current one to catch a command removed without warning, and MIRI-CLI-028 needs
the network to check advisories.

**Today:** this runs once J3 (#82) merges. It is built on a branch and awaits review.

### Scenario 3: an MCP server only

**What ships:** an MCP server in any language that has no CLI. Only MIRI-MCP applies, and it judges the server
fully. The cross-check against `--describe` leaves the score, because there is no CLI to compare against.
If the server has no gated tools, the level 2 checks leave the score too.

**Subject:** the command that starts the server over stdio, or its URL over HTTP.

```bash
miri conformance --family mcp --subject "node dist/server.js" --json      # proposed (#84)
miri conformance --family mcp --subject https://localhost:8765/mcp --json  # proposed (#84)
```

**When:** in the dev loop and in CI, like scenario 2. Because the checks call only plan tools and free
tools, a CI run spends nothing.

**Today:** this doesn't run either. The family waits on miri-standard#33 and on a first
draft of its definitions from arghos's maintainers.

### Scenario 4: a CLI and an MCP server together

**What ships:** a CLI and an MCP server over one core, built as a Python wheel. miri itself, arghos
(a prose checker and review panel) and wayfinder (which measures how hard a web app makes it to find an
answer) are this kind. People and agents drive their wheels as tools and never import them. arghos installs from git through pipx,
which builds the wheel.

**Families, and the subject each takes:**

| Family | Subject | Notes |
|---|---|---|
| MIRI-PY | The `.whl` file | As a tool: the five library MUSTs leave the score, once miri-standard#31 is accepted |
| MIRI-CLI | The console script's argv | The same checks as scenario 2 |
| MIRI-MCP | The server's launch command | Level 1 for every server; level 2 where tools are gated; plus check 2, the cross-check against the CLI |
| MIRI-SURFACE | `miri mcp` | miri only, because only miri ships a discovery server |

miri ships two MCP servers. `miri serve` is its producer server. Its tools write into a project and are
gated. MIRI-MCP's level 2 applies to it. `miri mcp` is its discovery server. It is read-only and gets
MIRI-MCP's level 1 and all of MIRI-SURFACE. MIRI-CONSUMER judges a third part, `miri consume`.

```bash
miri score dist/arghos-1.4.0-py3-none-any.whl                # today
miri conformance --family cli --subject arghos --json        # J3 (#82)
miri conformance --family mcp --subject "arghos mcp" --json  # proposed (#84)
```

Check 2 needs the CLI twin as well as the server. Issue #84 has not yet settled how a run is told about it.

**When:** the same stages as scenarios 1 to 3. At each stage the three tools dogfood the judge: miri runs
its own families in its own CI, and arghos and wayfinder will run them in theirs once miri can take their
CLIs and servers as subjects (tracker #95). Section 5 says which of those families fail their builds.

Those builds need to install miri-py. It is private for now and goes public soon. Until then, the
owner's own account gives arghos's and wayfinder's CI access to it. While miri-py stays private, its
`--describe` will say so, rather than claim a `pkg:pypi` identity it doesn't have yet.

## 5. One verdict for a product that ships several things

A product in scenario 4 is judged by up to four families. *We recommend* that each family keeps its own
score and grade, and that no blended number is ever reported. The consumption standard argues the same
way for its own two profiles: "a single score would not say which one is broken". When a wheel reaches Gold
beside a server with a broken gate, the report should show both. The maintainer then knows which artifact
to fix.

From separate grades, a CI gate follows. *We recommend* that a job fails when any applicable family
reports a MUST failure. A family that reports `undetermined`, because a MUST couldn't be assessed in that
run, doesn't fail the gate, since the standard says undetermined is not non-conformance. The job still
prints that grade, so nobody reads it as a pass. Both recommendations are now proposed to the standard as
miri-standard#35.

For arghos and wayfinder, the owner has decided how this applies today:

- Their builds fail on a MUST failure in MIRI-CLI, and in MIRI-MCP once that family exists.
- MIRI-PY only reports on their wheels for now, because a tool wheel fails the five library MUSTs. Once
  the standard accepts the tool kind (miri-standard#31), MIRI-PY fails their builds too.

## 6. The lifecycle

miri does two different jobs, and only MIRI-PY gets both.

### What miri writes, and what it only judges

For MIRI-PY, miri is the producer as well as the judge. `miri init` sets up the configuration and
metadata templates, `miri generate` analyses the source and writes `agent-metadata/*.json`, and `miri
build` builds the wheel with that metadata inside. `miri score` then judges the wheel. A wheel built with
a plain `poetry build` lacks the metadata. When the shared-layout audit scored miri's own checkout that
way, it got 37 with 11 MUST failures, against 98 when built with `miri build`.

For MIRI-CLI, MIRI-MCP and MIRI-SURFACE, miri writes nothing. A CLI's `--describe` and a server's
annotations are the product's own work, and miri only reads them.

Figure 3 shows both jobs, and what miri judges at each stage of a project's life.

![Top band, miri writes, MIRI-PY only: miri init sets up config and metadata templates, miri generate writes agent-metadata json files, miri build builds the wheel with them inside. MIRI-CLI, MCP and SURFACE write nothing. Bottom band, miri judges, every family: the dev loop, the CI gate that fails on a MUST failure, and the release with previous-release, network and execute](miri-families/3-lifecycle.svg)

*Figure 3. What miri writes, and what it judges at each stage.*

### The outputs

`miri score` writes a report in one of four formats: Rich text on the console, `lint-report-v1` JSON,
standalone HTML, or PDF. The report carries two scores:

- Conformance adds up the checklist weights of the checks that pass. It is gated by MUSTs and graded
  Gold, Silver or Bronze. A MUST failure makes the wheel non-conforming, whatever its score.
- Health weighs the violations by severity, under a versioned profile.

A check that needs something the run lacks, such as the network, `--execute` or a previous release, is
forfeited and reported. A forfeited MUST leaves the grade `undetermined`. The standard calls that the
correct answer for a default read-only run, and miri's own wheel gets it too.

`miri conformance` prints a smaller report in the `conformance-preview-3` format: how many checks the
family has, how many have a rule, how many passed and failed, the forfeited MUSTs and the grade.

Neither report is kept in a run folder, because miri keeps none. Instead, the owner decided that the
score report itself records what it judged: the wheel's SHA-256 and filename, the elapsed time, and that
no model ran. Step B1 (#91) adds those fields.

### Determinism

No family calls a language model. miri's runtime dependencies include no model SDK, and the shared-layout
audit scored the same wheel three times in each mode and got byte-identical reports once the timestamp was
removed. Three inputs can still vary, and miri takes each one only when asked: `--network` reads servers
miri doesn't control, `--execute` runs the wheel's own examples, and `build` runs the project's build
backend.

That fact has no field in `--describe` yet. The owner decided that miri waits for `describe-v2.json`
(miri-standard#32), which adds `uses_model`. miri then publishes `uses_model: false` on every command.

## 7. Today and planned

Figure 4 shows what each family can judge today and what is planned for it.

![Four cards. MIRI-PY: any wheel today; a tool kind planned in std 31. MIRI-CLI: subject fixed to miri with 24 rules for 43 checks, so miri only today; any argv planned in 82 and 83. MIRI-MCP: no family, nothing today; any server planned in 84 and std 33. MIRI-SURFACE: subject fixed to miri mcp with 12 rules for 18 checks, miri only today, no issue yet](miri-families/4-status.svg)

*Figure 4. What each family can judge today, and what is planned.*

Running `miri conformance` on miri today gives these results:

| Family | Checks | With a rule | Passed | MUSTs forfeited | Grade |
|---|---|---|---|---|---|
| `--family cli` | 43 | 24 | 24 | 15 | undetermined |
| `--family surface` | 18 | 12 | 12 | 6 | undetermined |
| `--family consumer` | 18 | 15 | 15 | 3 | undetermined |

Each family's subject is fixed in `src/miri_py/miri.yaml`: the CLI family runs `python -m miri_py`, and
SURFACE runs `python -m miri_py mcp`. J3 (#82) adds `--subject`, which points the CLI family at another
program. Nothing yet points SURFACE elsewhere.
In the CLI family, the 15 MUSTs without a rule are 006, 021, 023, 024, 026, 027, 028, 030, 031, 032, 034,
035, 036, 037 and 038. The command exits 1 only when a check fails, so a CI job that ran it today would
pass with those 15 MUSTs unchecked.

The planned work is tracked in miri-py issues under tracker #95:

| Issue | Step | What it changes for the families |
|---|---|---|
| #80 | J1 | Guards the judge. `analyze_code` is marked read-only, yet the packaging tools it calls run the project's `setup.py`; it becomes a gated tool |
| #81 | J2 | Brings miri's error codes in line with the standard's five, so the CLI rules can accept them from any product |
| #82 | J3 | Adds `--subject` to `miri conformance --family cli`, so the CLI rules run against any program in any language |
| #83 | J4 | Writes rules for the 15 missing CLI MUSTs, so the grade can be determined |
| #84 | J5 | Builds MIRI-MCP: the cross-check first, then the family's rules once its definitions are released |

The owner has decided how #82 works, as scenario 2 describes it. It also loosens five rules (001, 003,
015, 016 and 040) that ask for more than their checks do. For #84, the owner's review settled that
MIRI-MCP judges a server with no CLI, and that the cross-check is conditional.

SURFACE has no such issue yet. Among these projects only miri ships a discovery server, so no other
project is waiting for SURFACE to take a subject.

## 8. Languages and repositories

Three of the families probe a running program. MIRI-CLI, MIRI-MCP and MIRI-SURFACE start it, send it
arguments or MCP requests, and read what comes back. Since that probing works the same in every language,
miri-py can judge a Go CLI or a TypeScript server as readily as a Python one. Only MIRI-PY reads a
Python-specific artifact.

**The owner's decision:** every family above lives in miri-py. There is no separate miri-cli or miri-mcp
repository. A new language gets its own linter repository for its artifact checks only, such as a crate
linter for the planned Rust agent metadata or a module linter for Go. The owner does not want
a monorepo, so each of those linters keeps its own repository.

**The open question:** does a Rust or Go linter reuse miri-py to judge CLIs and MCP servers, or reimplement
those families in its own language?

*Recommendation:* miri-py stays the one judge of MIRI-CLI and MIRI-MCP for every language, and a Rust or
Go linter judges only its own artifacts. Because those families already work from outside the program,
a second implementation would add nothing a Rust or Go product needs. It would also drift from the first.
miri's error codes have already drifted from the standard's own table (miri-standard#30). The price of
one judge is a Python tool in a Rust project's CI. Installing it takes one `pipx install`.

## 9. What we ask of the standard

The standard owns the families: the IDs, definitions, levels and conditions. miri-py implements them, and
eight open issues hold what it needs from the standard. The umbrella, miri-standard#34, lists the other seven,
the first five in the order miri-py needs them:

| Issue | Proposal | What it unblocks |
|---|---|---|
| miri-standard#30 | The five error codes are a floor; a tool may add documented codes | CLI checks 013 and 033 judging every tool the same way; MIRI-MCP's error check |
| miri-standard#32 | `cli-describe-v2` with `uses_model`, `open_world` and `error_codes` | CLI rules that read what to probe from the subject; MIRI-MCP's cross-check |
| miri-standard#31 | A declared tool kind, and five MIRI-PY checks conditional on a library | Scenario 4's wheels gating their builds on MIRI-PY |
| miri-standard#33 | MIRI-MCP, a family for any MCP server | Scenarios 3 and 4 |
| miri-standard#35 | Which families apply to a product, one grade per family, and the gate | Section 5's verdict, applied the same way by every linter |
| miri-standard#36 | Five places where the overview pages give old check counts | Nothing; a docs fix |
| miri-standard#37 | MIRI-PY-019, 020 and 023 accept a tool installed from git, with a `pkg:generic` purl | One purl for a tool's CLI and wheel, without running an index for the checks |

The standard answered on December 21 with a plan for 0.10.0. It accepts #30, #31, #32, #35 and #36, and
moves #33 to 0.11.0:

- Issue #30 makes the five codes a floor, and declines to add `RESOURCE_NOT_FOUND` and `INTERNAL`, because a defined
  code obliges every CLI to raise it. Tools declare those two as their own.
- Issue #32 ships its `destructive` clarification against `cli-describe-v1` at once. The new fields wait for v2.
- Issue #31 amends `lifecycle-v1` for `artifact_kind` rather than publishing a v2.
- Issue #35 accepts one grade per family and the gate. Which families apply comes from the describe document's
  `identity.purl`: a CLI and a server with the same purl are one product. A server serves its describe
  document through a reserved read-only MCP tool, and the schema loses its `cli-` name at v2.
- For #33, a tool is gated when it spends, runs project code or is destructive, and every hint must be
  present. A tool pairs with its command by a declared link, and a run pins a fixture workspace.
- A Core run reports Core-conforming or not, with no Bronze, Silver or Gold band.
- 0.10.0 also gives the error envelope its own specification, `standards/error-envelope.md`, and schema,
  `error-envelope-v1.json`. The code table moves there, so MIRI-CLI and MIRI-MCP both cite it. A
  specification may refine a standard code, as the Discovery Contract does with `INVALID_INPUT` and
  `UNAUTHENTICATED`.
- The describe schema at v2 is `describe-v2.json`, without the `cli-` prefix.
- Issue #37 is accepted for 0.10.0. The wheel checks will accept a tool installed from git, with a `pkg:generic`
  purl, and `miri_describe` is accepted as the reserved tool's name.

Issue #35 asks the standard to adopt section 5's two recommendations, and to say whether a product declares
its artifacts or the linter finds them. That answer also settles how MIRI-MCP's check 2 learns that a
product ships a CLI. A comment on #33 asks the same question for that check alone.

Issue #36 lists the stale counts. `standards/README.md` gives 15 consumer checks and 16 surface checks,
`standards/consumption/README.md` gives the same two numbers, and a diagram in `consumer-conformance.md`
still says 15. The check folders and both conformance documents have 18 of each.

One smaller point needed no issue of its own. MIRI-MCP needs the error code table too, for servers with
no CLI, and miri-standard#33 asked where it should live. The standard settled it on its `release/0.10.0`
branch: the table moved out of the CLI spec into `standards/error-envelope.md`. CLI section 2.6 keeps its
number as the command-line binding, so existing citations still resolve.

## Sources

All counts were taken on December 20, 2026.

- MIRI-PY: `miri_py.features.score.get_registry().active()`, provenance `20af27d`, standard 0.9.0.
- MIRI-CLI, SURFACE and CONSUMER: the check files under `standards/cli/checks/` and
  `standards/consumption/checks/` at the standard's `origin/main`. The CLI spec's scope is in
  `standards/cli/cli-lifecycle-specification.md` (purl types at line 149, private CLIs in section 8); the
  planned profiles are in `standards/rust/README.md` and `standards/go/README.md`.
- Conformance: `miri conformance --family cli|surface|consumer --json` at `d27d5f7`, with the fixed
  subjects in `src/miri_py/miri.yaml:22-32` and the exit code in
  `src/miri_py/features/meta/cli/conformance.py:51-52`.
- miri's own score, determinism and the owner's decisions: `docs/project/shared-layout.md` sections 2 and
  10, and `docs/project/shared-layout/plan.md`.
- Issues: miri-py #80 to #84, #91 and #95, with the owner's comments on #82 and #84; miri-standard #30
  to #37.
