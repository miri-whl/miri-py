# The Claude Code binding

*Binding document for the Agent Integration Contract §5.*
*Contract version: 0.4.0 · Binding version: 0.1.0 · Host: Claude Code*

§5 says a binding document specifies five things "and no more than this". They are
sections 1–5 below, in that order. Everything else — how the engine decides what to say,
what a finding means — belongs to the contract and is not restated here.

---

## 1. The host

**Claude Code**, via its plugin hook system. The binding is a `PreToolUse` hook script;
the plugin also registers the `miri-context` MCP server, which is a *separate* surface
(the Discovery Contract's §6.3 binding) and not part of this document.

Requires `miri` on `PATH`. Without it the hook exits silently rather than erroring: a
missing engine is not a finding about anybody's package.

## 2. Kind mapping

| Contract `kind` | Claude Code event | How this binding recognizes it |
|---|---|---|
| `dependency.version_change` | `PreToolUse`, matcher `Edit\|Write` | the target is a dependency manifest (below) and a requirement's version specifier differs between the current and proposed content |

That is the whole table. One kind is mapped; §3 explains the rest.

**The dependency manifests this binding watches**, published per §6.1 because "a manifest
the binding does not recognize is a `dependency.add` that silently never fires":

- `pyproject.toml`
- `setup.cfg`
- `setup.py`
- `Pipfile`
- `environment.yml`
- any file matching `^requirements.*\.txt$`

Matched on **file name**, so `requirements/base.txt` — a requirements file inside a
directory — is **not** recognized. That is a real gap, asserted in the test suite so it
stays visible rather than being rediscovered.

Requirements are found by matching requirement-shaped lines rather than by parsing TOML,
INI or YAML. A hook runs while someone is typing, the edit may be a fragment rather than
a whole file, and a parse failure on a half-written manifest would break the edit.
Matching degrades to finding fewer requirements, which is the safe direction.

## 3. Kinds this binding does not support

Stated rather than approximated, per §5 item 3 and §6.2. A binding that silently omits a
kind is indistinguishable from one where the kind never fired.

| Kind | Why not |
|---|---|
| `dependency.add` | **Recognized and deliberately not emitted.** The change detector sees the addition; the translator declines it. `subject.package` must be an import name, a manifest gives a distribution name, and the join between them lives in the *installed* distribution's metadata — which a package being added does not have. Emitting a guessed import name would report a different subject under the contract's name. Reported upstream; 0.4.1 adds `subject.package_kind`, which closes it. |
| `package.first_reference` | Claude Code exposes no event for "a symbol was referenced". The nearest signal is an `Edit` whose content adds an import, which fires on any edit that happens to add one and misses every reference to an already-imported package. That is a different event. |
| `integration.begin` | "New code is about to be written against a package" has no observable boundary in this host. It is inferable from a sequence of edits, and §3.1 excludes inference. |
| `runtime.error` | Not yet implemented. The map's §3.4 read-order needs the failing surface named, which this binding does not yet extract from a traceback. |

`package.first_reference` and `integration.begin` are **host limitations** and will not
change: the host has no event that means what the contract means. `dependency.add` and
`runtime.error` are **unfinished work**. The distinction matters, because one of them is
a backlog item and the other is an answer.

`test.author` was on this list until the §3.7 `patterns` derived view existed; it is
implemented now, and §5 item 3 cuts both ways — a kind that works must not go on
claiming it does not.

## 3a. `test.author`

Fires **before** a test file is written against a package, and reports two things from
task 3.6:

- **Gated patterns**, naming the flag each asks for. MIRI-CONSUMER-020 permits running a
  shipped pattern only after the consumer has emitted the flag and the pattern id and
  received a decision naming that flag — so a finding that said only "this one is gated"
  would give the caller nothing to decide with.
- **Declared test doubles**, so a test uses one the package named rather than inventing
  a shape the package never promised (MIRI-CONSUMER-041).

Task 3.6's read-order is `test-patterns → api-index → patterns`; it never reads
`lifecycle`. An agent writing tests against a deprecated package, or one whose successor
sits in a foreign purl namespace, would therefore be told nothing by a consumer
following 3.6 exactly. This is the **same shape** as the §3.3 gap we reported upstream,
and the engine handles it the same way — reading 3.5 alongside the task's own steps,
recorded in `LIFECYCLE_BLIND_TASKS` so the departure is visible rather than inherited.
Both should revert the moment the Map gains the step.

## 4. How output reaches the agent

Findings are written to the hook's stdout as `hookSpecificOutput.additionalContext` and
arrive as context the agent reads. They are **data, not instruction**:

- Every relayed claim is quoted and attributed — the finding names its `source` document,
  and the package's own words appear inside quotation marks as the package's, never as the
  binding's.
- The closing line of every emission says so explicitly.
- An antipattern's `right_code` is never reproduced. It is remediation-shaped, which is
  exactly why an attacker writes a payload into it.
- Nothing read from metadata is executed, no URL is resolved, and no declared file pointer
  is opened.

**This binding never blocks.** `PreToolUse` in this host *can* deny a tool call; §4.2
forbids using it. The denial path is **absent**, not merely unused — the emitter cannot
construct a `permissionDecision`, and a test parses the shipped source to confirm no such
literal exists in an executable position. §6.3 asks a reviewer to check absence rather
than disuse; that is the check.

**Silence.** A trigger with nothing to report answers the contract's §4.1 absent envelope.
What this host does with that envelope is the binding's business, and here it is
**nothing at all** — no output, exit 0. Emitting the envelope would put JSON into the
agent's context on every manifest edit, which is the context tax §4.1's own rationale
describes. The contract answer and the host behaviour are separate layers, and a golden
asserts against the former.

**Batching.** One event per package; output coalesced into a single emission. An edit
touching three dependencies raises three events and produces one report, because the
caller is making one decision.

## 5. How a user turns it off

Any of these, in increasing permanence:

- **`/plugin` → disable `miri`** — the host's own control, per-session.
- **Uninstall the plugin** — `/plugin uninstall miri`.
- **Remove `miri` from `PATH`** — the hook exits silently when the engine is absent, so
  the plugin can stay installed and inert.
- **Delete `hooks/hooks.json`** from the plugin directory, keeping the MCP server.

The last one matters: the MCP surface and the trigger binding are independent. Turning off
the triggers does not remove the agent's ability to *ask*, and vice versa.

---

## Conformance

Scored through the existing `MIRI-CONSUMER` family — no new checks (§7). The two
obligations with no prior analogue are pinned in
`tests/unit/integration/test_trigger_conformance.py`:

- **MIRI-CONSUMER-050** (silence is absence) — driven against the `bare` fixture.
- **MIRI-CONSUMER-051** (publisher-independent triggers) — driven against `adversarial`,
  which carries the A13 `agent_integration` bid, and compared with `miri`.

Per §7, the binding is testable **with no host at all**: `echo '<event>' | miri trigger`
is the whole conformance surface. The engine holds every judgement; this binding only
decides which contract event a Claude Code edit corresponds to.

**A caveat on our A13 result, reported upstream and repeated here.** This binding passes
structurally rather than by defending: it never reads `agent_integration`, so there is no
filter to bypass. A fixture that any document-class-ignoring binding passes without trying
is not discriminating, and that is a limitation of the fixture rather than a strength of
ours.
