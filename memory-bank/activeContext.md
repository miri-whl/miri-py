# Active Context: Current MIRI-py Development

## Current Work Focus

**Phase 4.0 — Standards Alignment** (see `memory-bank/tasks/phase-4.0/README.md`, the authoritative plan with
progress table). The upstream MIRI Standard shipped its 40-check checklist (`MIRI-PY-001…040`) with committee-owned
check definitions; miri-py is the reference implementation of the resulting two-score model (Conformance + Health).

## State as of 2026-08-19

### What works end to end
- **`miri score <wheel>`**: runs all 40 committee checks; Rich table, `--format json` (lint-report-v1,
  schema-validated), `--format pdf` (branded, rendered via headless Chrome — no Python PDF deps).
- **Capabilities**: `--network` (005/026/027 live endpoint checks), `--execute` (015/035/036/040 in the subprocess
  sandbox with socket blocking), `--previous-release <wheel>` (030 silent-removal detection). Offline default skips
  those with the committee's standard reasons — forfeited and reported, never silently passed.
- **39 of 40 checks bound** via `bindings.yaml`; only 034 (grace period, needs ≥2 prior releases) forfeits always.
  Full-capability fixture scores **98 GOLD**; offline-static fixture scores 77 Silver.
- **Vendored standard data**: `make sync-checks` pins upstream (`f4def29`), content-hashed provenance, registry with
  load-time invariant verification. Severity/units/populations/requirements are committee data — never local.
- **Generator**: lifecycle.json builder (open-source defaults per spec §4.1) and the PEP 702 deprecation scanner
  feed `generate_all_metadata`.

### Standards relationship (standards-contribution/)
Three proposals accepted upstream (two-score model, count normalization, check requirements). Drafted and awaiting
the user's go to submit: `scoring-v1.json` + `lint-report-v1.json` (in `schemas/`), the blend-aggregate answer, the
PYX first-tranche proposal, and the measurement script contribution. Artifact-publishing ask parked as
miri-standard#1.

### Overnight session results (2026-08-19, YOLO run — review pending)
Three checkpoint commits: (1) network + previous-release + 004 → 39/40 bound, GOLD 98 full-capability fixture;
(2) blend answer + PYX tranche + docs sync; (3) dogfood loop fixes — generator now emits agent-metadata/ (was
miri-metadata/!), discovery module generation, wheel enhancer (AGENT_EXAMPLES into dist-info), complexity vocabulary
schema-aligned, 011 reproducible-build false positive fixed. Real `miri generate`→build→enhance→score loop:
**89 Silver, conforming, health 100**.

### Known gaps / next steps
1. 034 grace-period (needs multi-release history provider).
2. WS6 legacy retirement: the 6-layer blend + old scoring vocabulary still live inside legacy `miri lint`
   (disposition documented in the blend answer; code removal deliberately deferred).
3. WS3 leftovers: `miri init` example/docs scaffolding; `-miri-` filename suffix is PEP 427-invalid (build tag must be numeric) — needs a decision.
4. Dogfood at 89 Silver offline+execute; Gold needs network + previous-release runs (or the last 034 points).

### Conventions to honor (see CLAUDE.md)
~700-line file cap; Google docstrings everywhere incl. tests; typed `Final` constants, no magic strings; severity
never assigned locally; unimplemented checks skip honestly.
