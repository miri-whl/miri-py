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
- `harness/tasks.py` — the task model: executable ground truth only
  (a pytest suite decides pass/fail).
- `harness/symbol_check.py` — the hallucinated-symbol checker: every
  attribute the agent's code touches on the target package, AST-checked
  against the real importable surface.
- `harness/transcripts.py` — append-only run records with honest
  `api_mode`; canned rows are structurally impossible to mark as real.
- `harness/grading.py` — subprocess pytest grading of an agent's answer.
- `harness/agents.py` — the adapter protocol; the only shipped adapter
  refuses with a pointer to the pre-registration.

The MCP consumer used by conditions 4/5/7 is `miri mcp` (see
`miri_py.mcp`); its invocation log is the organic-discovery (H5) metric.
