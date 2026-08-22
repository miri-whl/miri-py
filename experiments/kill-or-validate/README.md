# Kill-or-validate experiment harness

Implements the runnable machinery for the pre-registered experiment in
[`docs/validation/kill-or-validate-preregistration.md`](../../docs/validation/kill-or-validate-preregistration.md).
**No API keys, no model calls live here yet**: the agent adapter deliberately
refuses to run until the pre-registration is frozen and the run is funded —
the harness cannot produce accidental (or fabricated) results.

What is implemented and testable today:

- `harness/conditions.py` — the 7 paired conditions and the symmetric
  context-assembly rules (conditions differ only in information, never
  framing).
- `harness/symbol_check.py` — the hallucinated-symbol checker: every
  attribute the agent's code touches on the target package, AST-checked
  against the real importable surface.
- `harness/runner_support.py` — everything else, in one module: the Task
  model (executable ground truth only — a pytest suite decides
  pass/fail), append-only Transcript records with honest `api_mode`
  (canned rows are structurally impossible to mark as real), subprocess
  pytest grading, and the AgentAdapter protocol whose only shipped
  implementation (`UnfundedAdapter`) refuses with a pointer to the
  pre-registration.
- `harness/test_harness.py` — the 12 integrity tests: condition
  symmetry, real-vs-hallucinated symbol detection, and the structural
  impossibility of pre-authorization results.

The MCP consumer used by conditions 4/5/7 is `miri mcp` (see
`miri_py.mcp`); its invocation log is the organic-discovery (H5) metric.
