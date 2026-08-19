# Phase 4.0: Standards Alignment — Checklist, Alerts, and the Two-Score Model

**Status**: 🔨 IN PROGRESS — ~48% complete (see Progress below)
**Priority**: HIGH
**Estimated Duration**: 6–8 weeks across 6 workstreams
**Dependencies**: Phase 2.7 (Real Quality Assessment) ✅ COMPLETE
**Upstream basis**: miri-standard as of commit `f4def29` (2026-08-19; + committee-assigned `requirements` field — check-requirements proposal accepted)

## Progress

*Last updated: 2026-08-18 (evening). Percentages are effort-weighted estimates, not checkbox counts (10 of 70
boxes ticked; WS1 fully done). Effort weights reflect that WS4's 40 checks are the bulk of the phase.*

| Workstream | Effort weight | Done | Status |
|---|---|---|---|
| WS1 Check-definition consumption | 15% | 100% | ✅ Complete: mirror, sync, validation, provenance, models+registry, finding model, rule mapping |
| WS2 Two-score engine | 15% | ~75% | 🔨 Scorers, profiles, no-naked-scores, A/B test, count-normalization proposal done; legacy-machinery retirement and blend disposition remain |
| WS3 Generator (lifecycle, PEP 702) | 15% | ~55% | 🔨 Schema vendored, lifecycle builder + PEP 702 scanner done and wired into generate; init templates + build-path wiring remain |
| WS4 The 40 checks | 35% | ~25% | 🔨 Runner + WheelContext + 10 native checks (cat A/B); skip semantics now committee-data-driven (requirements field consumed); declarative bindings |
| WS5 Report format + schemas + PDF | 12% | ~40% | 🔨 Both schema drafts done + report builder proven against them; remaining: submit upstream, CLI wiring, Rich rework, PDF |
| WS6 Cleanup + PYX namespace | 8% | 0% | ⏳ Not started |
| **Overall** | 100% | **~48%** | Generator produces lifecycle.json + derived deprecations; next: WS4 category D checks (018-023) against real generated fixtures |

## Overview

The miri-standard repo shipped a major update on 2026-08-18: a numbered 40-check linter checklist
(`MIRI-PY-001`…`040`), a new required `agent-metadata/lifecycle.json` (identity/advisory/support metadata), deprecation
coherence requirements (PEP 702), conditional PEP 770 SBOMs, and — in response to our scoring proposal — the two-score
architecture (Conformance + Health) with committee-owned per-check **check definitions**
(`standards/python/checks/*.yaml`) that fix severity and violation units centrally.

> **Vocabulary note (2026-08-18):** upstream commit `8ad88364` renamed `alerts/` → `checks/` and
> `alert-v1.json` → `check-v1.json`, settling the vocabulary as requirement → *check* → *violation*
> ("alert" is reserved for tooling layers, matching SARIF's rule/result split). This plan and our code
> use "check" throughout.

Phase 4.0 brings miri-py into conformance with all of it. Roughly half the new 100-point score sits in territory the
linter does not touch today (Identity & Security 25 pts, Deprecation Coherence 25 pts), and the scoring/ID model must be
restructured around the standard's definitions.

### Reference documents

- Upstream: `standards/python/linter-checklist.md`, `lifecycle-security-metadata.md`, `artifact-lifecycle.md`,
  `checks/` (40 YAML), `schemas/check-v1.json`, `schemas/lifecycle-v1.json`
- Ours: `standards-contribution/scoring-model-proposal.md` (accepted with amendments),
  `standards-contribution/miri-standard-response-scoring-model.md` (the maintainers' response),
  `standards-contribution/upstream-artifact-publishing-feedback.md` →
  [miri-standard#1](https://github.com/miri-whl/miri-standard/issues/1)

### Binding obligations from the maintainers' response

1. Bind finding IDs to the `checks/` YAML files (not the markdown table); severity disagreements are filed as issues
   against the check file, never overridden locally.
2. Draft `scoring-v1.json` and `lint-report-v1.json` as **cross-language** schemas (must serve `MIRI-CLI-NNN` too),
   with **versioned profiles** (`balanced@1`) and a defined **count-normalization** stance for the baseline method.
3. Reproduce the Wheel A/B worked example end-to-end from shipped severity data (MIRI-PY-015 = MEDIUM per failing
   example → health 95.6 vs 17.6 under `balanced`, conformance 74 for both).
4. Any future PYX security-scanning check MUST route advisory lookups through the wheel's declared `advisory_sources`
   (never a hardcoded pip-audit path).

---

## Workstream 1: Check-Definition Consumption Infrastructure ⬅ FOUNDATION

Everything else depends on this. The check definitions become the single source of truth for check identity, level,
weight, severity, and violation unit.

- [x] **Vendored mirror** at `src/miri_py/linter/checks/data/` (ships in the wheel; offline-safe), following the
  ruff/typeshed pattern per issue #1 §5. Pinned to upstream `f4def29` (requirements field, population units).
- [x] **Sync command** (`make sync-checks` → `scripts/sync_checks.py`): fetches `standards/python/checks/*.yaml` +
  `check-v1.json` at a **pinned upstream commit SHA**; the only writer of the vendored directory.
- [x] **Sync-time validation**: every file validates against `check-v1.json`; exactly 40 active `MIRI-PY-` IDs; active
  weights sum to exactly 100; ID/filename coherence enforced. Registry re-verifies at load time.
- [x] **Provenance lockfile** (`data/PROVENANCE.json`): upstream SHA, checklist version, sync date, content hash.
  Lint reports surface this (WS5).
- [x] **Check model + registry** (`miri_py.linter.checks`): typed Pydantic loader for check-v1 YAML; lookup by check
  ID; exposes level, weight, category, `conditional`, `severity.default` (+numeric), `severity.violation_unit`,
  descriptions, suggested fix, references. 12 unit tests in `tests/unit/linter/checks/`.
- [x] **Finding model rework** (`checks/findings.py`): `Violation` carries check ID, committee severity
  (`Violation.for_check` stamps it from the definition), location, and counts in the check's `violation_unit`;
  `CheckOutcome` models pass/fail/skip with skip-reason scoring treatment. (Retiring free-text findings from the
  legacy validators happens with the rule mapping below.)
- [x] **Internal rule mapping** (`checks/mapping.py`): all 134 legacy codes carry an explicit disposition —
  84 report under a MIRI-PY check (conformance), 41 are earmarked as future `MIRI-PYX` extension candidates
  (including all SEC rules, which must route via advisory_sources when proposed), 9 stay internal-only.
  Coverage test asserts no legacy code can be added without a disposition.

**Exit criteria** ✅ MET: registry loads 40 checks from the vendored mirror; invariants tested; lookups carry
standard ID + committee severity (MIRI-PY-015 → MEDIUM per failing example, per the Wheel A/B example).

## Workstream 2: Two-Score Engine

Replaces the current severity-guessing and blended scoring for conformance purposes.

- [x] **Conformance scorer** (`checks/scoring.py`): additive — Σ weights of passing checks; failing MUST ⇒
  non-conforming, reported score capped at 74; condition-not-applicable skips score full weight;
  previous-release-unavailable skips forfeit weight and are reported; Gold/Silver/Bronze/non-conforming bands.
- [x] **Health scorer** (`checks/scoring.py`): baseline weighted-linear `max(0, 100 − Σ(wᵢ × countᵢ))` with
  committee severities; versioned profiles `strict@1` / `balanced@1` / `lenient@1` seeded from the existing presets;
  unknown profiles rejected loudly. (Wiring the three annex methods behind declarations: pending.)
- [x] **No naked scores**: `HealthScore` requires method + profile; `TwoScoreResult` carries checklist version
  and the pinned checks commit SHA.
- [x] **Count normalization proposal** (`standards-contribution/count-normalization-proposal.md`, pending
  upstream review): baseline keeps **raw counts**; the report carries `population` per outcome with
  `violation_density` as a derived, never-scored field. Grounded in a 400-wheel scan (populations span 5–14,591
  files); preserves the validated Wheel A/B numbers; avoids ~18 new per-check population definitions (a divergence
  surface). `CheckOutcome.population` + `violation_density` implemented. Feeds WS5 schema draft.
- [ ] **Retire the conflicting machinery**: substring-matching severity bucketing in `models/results.py`
  (`_convert_to_violation_count`); the second scoring vocabulary in `constants/scoring.py`; reconcile
  `ComplianceLevel` naming with the standard's grade bands.
- [ ] **Blend disposition**: the 6-layer weighted blend becomes an explicitly vendor-labeled diagnostic (or is
  dropped) — never presented as a standard score. Answer the maintainers' open question (§5 of their response) with
  our position.
- [x] **Wheel A/B reproduction test** (`tests/unit/linter/checks/test_scoring.py`): reproduces conformance 74/74
  and health 95.6/17.6 exactly from vendored severity data (maintainers' response §4-3 satisfied).

**Exit criteria**: both scores computed from check-definition data alone; A/B test green; no code path assigns severity locally.

## Workstream 3: Generator Side — New Required Metadata

Our own builders must produce what the new checks validate, or every wheel we build fails our own linter.

- [x] **Vendor `lifecycle-v1.json`** into `src/miri_py/schemas/` (fetched by `scripts/sync_checks.py` at the
  pinned SHA alongside the check definitions).
- [x] **Lifecycle builder** (`builders/lifecycle_builder.py`): PEP 503-normalized purl; open-source defaults
  (public OSV, PyPI JSON update_check) injected per spec §4.1; private distribution requires explicit sources per §5
  (guessing is a build error); schema-validated before writing — an invalid lifecycle.json is a build failure.
- [x] **PEP 702 extraction** (`parsers/deprecation_scanner.py`): AST scan (no imports) for all decorator
  spellings incl. methods; replacement + removal_version parsed from messages; derives schema-shaped
  `deprecations` entries with missing replacements kept visible for check 028.
- [~] **Wire into generation**: `generate_lifecycle()` added to `MetadataGenerator.generate_all_metadata`;
  `miri init` templates and build-path wiring still pending.
- [ ] SBOM generation is **out of scope** (auditwheel ≥6.5.0 territory); we only *detect and validate* in WS4.

**Exit criteria**: `miri build` output passes MIRI-PY-018/019/020/021/023 and 029 against our own linter.

## Workstream 4: Implement the 40 Checks

Implementation classes keyed by check ID, consuming the WS1 registry. Grouped by checklist category with current
coverage noted:

### A. Packaging Baseline (001–005) — 3 of 5 live
- [x] 001–003 implemented natively in `checks/implementations.py` (structure/RECORD coherence, core-metadata +
  PEP 503 name coherence, PEP 440 scheme) over the shared `WheelContext`.
- [ ] 004: build-config evidence isn't visible inside a wheel — needs project-dir mode.
- [x] 005: skipped via the committee's `requirements: [network]` field (no hardcoded skip; live lookup pending network-enabled mode).

### B. Agent Metadata Core (006–013) — 7 of 8 live
- [x] 006–008, 010: presence + schema validation reading straight out of the wheel (`WheelContext` supersedes the
  `_find_metadata_file` TODO); violations counted per schema error.
- [x] 009: conditional — validates when present; absent → condition-not-applicable (non-initial not determinable
  offline).
- [ ] 011: `generated_at` build-window comparison.
- [x] 012: `sdk_version` coherence per metadata file (replaces the `_check_cross_file_consistency` stub).
- [x] 013: strict RFC 8259 parse (NaN/Infinity rejected), population = JSON file count per committee unit.

### C. Examples (014–017) — weak
- [ ] 014: `examples/quickstart.py` presence.
- [ ] 015 *(new, hard)*: compile every example; execute in a sandbox (subprocess isolation, timeouts, no network,
  credential-requiring examples exempted per spec). Violation unit: each failing example.
- [ ] 016 *(new)*: `AGENT_EXAMPLES.json` ↔ files on disk, both directions.
- [ ] 017 *(new)*: error-handling demonstrated (AST heuristic: try/except or documented error paths in examples).

### D. Identity & Security (018–027) — all new, 25 pts
- [ ] 018: `lifecycle.json` present + valid against `lifecycle-v1.json`.
- [ ] 019: purl name+version exactly match `dist-info/METADATA` (purl parsing utility needed).
- [ ] 020: `distribution` set; `registry` a well-formed index URL.
- [ ] 021: ≥1 `advisory_sources` entry, valid type + URL.
- [ ] 022: `distribution: private` must not rely solely on public OSV.
- [ ] 023: `update_check` type/URL valid (pypi-json or pep700-index).
- [ ] 024 *(conditional)*: binary-extension/bundled-component detection (compiled extensions, vendored shared libs) ⇒
  `.dist-info/sboms/` must exist and cover them.
- [ ] 025 *(conditional)*: SBOM component purls well-formed.
- [ ] 026: `vex` URL, if present, serves OpenVEX/CycloneDX VEX (SHOULD — network-dependent).
- [ ] 027: `support.security_policy` present and resolvable (SHOULD).

### E. Deprecation & Lifecycle Coherence (028–035) — all new, 25 pts, hardest
- [ ] **Previous-release acquisition**: fetch prior release via declared `update_check`; cache; degrade to
  *skipped/forfeited (reported)* when unavailable. Needed by 029/030/031.
- [ ] 028: every deprecated-listed interface carries `@deprecated`; message names replacement + removal version
  (static analysis of wheel sources).
- [ ] 029: every PEP 702 marker appears in `migration-guide.json` `deprecations`.
- [ ] 030: no silent removals — public interfaces removed since prior release were previously listed in
  `deprecations` (API-surface diff: prior `sdk-manifest.json` vs current).
- [ ] 031: every `replacement` resolves in the new `sdk-manifest.json`.
- [ ] 032: every `removal_version` > current version (PEP 440 comparison).
- [ ] 033: `support.status` enum; deprecated/eol ⇒ `replacement` present.
- [ ] 034 (SHOULD): ≥2-release grace period (needs release history).
- [ ] 035 (SHOULD): importing/calling deprecated interfaces emits `DeprecationWarning` (sandboxed execution, shares
  WS4-C infrastructure).

### F. Discovery & Degradation (036–040) — weak
- [ ] 036: package-level discovery APIs importable and coherent (sandboxed import).
- [ ] 037–039: docs dir, `TEMPLATES.json` ↔ files, prompt-templates structure.
- [ ] 040 *(new)*: graceful degradation — package imports and functions with all Miri metadata stripped (strip-copy +
  sandboxed import test).

**Exit criteria**: all 40 IDs report pass/fail/skipped with correct conditional semantics; category and total weights
reconcile to the checklist.

## Workstream 5: Report Format & Standards Deliverables

- [x] **Draft `scoring-v1.json`** (`standards-contribution/schemas/`): severity vocabulary, baseline method with
  raw-count rule, versioned profiles as normative data (`x-standard-profiles`), annex methods, Wheel A/B reproduction
  anchor. Cross-language (serves MIRI-CLI identically).
- [x] **Draft `lint-report-v1.json`** (`standards-contribution/schemas/`): per-check outcomes with skip reasons,
  graded violations, both scores with scoring declaration, committee-population rules (MUST where population_unit is
  defined, MUST-omit otherwise), checklist provenance (version + commit + content hash), linter identity. Proven by
  construction: `checks/report.py` builds conforming reports, schema-validated in tests.
- [ ] **Submit both upstream** (PR to miri-standard; they are expected deliverables per the response §3.2).
- [ ] **Implement the report** as a miri-py output format (`--format json` conforming to the schema); rework Rich
  console output around check IDs, the two scores, and grade band.
- [ ] **Branded PDF report** (`--format pdf`): a shareable, MIRI-branded rendering of the same report — logo
  (`assets/img/miri-green.png`, packaged into the wheel so installed users get it), header with package name/version,
  both scores + grade band prominently, per-category check table with pass/fail/skipped, violations with suggested
  fixes from the alert definitions, and the provenance footer (checklist version, profile, linter version, date).
  The JSON report is the single data source — the PDF is a pure rendering of it, never a second computation path.
  Decide the rendering stack up front (HTML/CSS template → WeasyPrint vs. reportlab; prefer the former for
  maintainable layout, but it must be an optional dependency — `miri[pdf]` extra — with a clear error when absent).
- [ ] Respond on [miri-standard#1](https://github.com/miri-whl/miri-standard/issues/1) once the vendored-mirror bridge
  lands; offer the tier-2 CI workflow (generate + validate + attach release assets).

## Workstream 6: Cleanup & Extension Namespace

- [ ] **Fix the rule-engine wiring gap** (pre-existing): ~30 rule definitions reference validator modules that don't
  exist (`miri_py.linter.validators.wheel.*` etc.) and bare class names that can't import — most of the 118 declared
  rules never execute. Decide per rule: implement, fold into a MIRI-PY check, or retire. Must be resolved before we
  credibly claim the reference-implementation role.
- [ ] **Profile files** (`rules/profiles/`) reference nonexistent codes (`DOC-001`, `QUAL-001`…): clean up or retire in
  favor of checklist categories.
- [ ] **PYX proposals**: draft `MIRI-PYX-NNN` check files (weight 0, health-only) for our quality dimensions — external
  packaging tools, code-quality analyzers, security scanning — and submit upstream. Security-scanning PYX checks
  route through `advisory_sources` (binding obligation #4). Blocked until WS1–WS5 are stable.
- [ ] **Docs**: QUICKSTART/README/mkdocs updated for the two-score model; `standards-contribution/` docs marked
  superseded where upstream has absorbed them.

---

## Sequencing

```
WS1 (checks infra) ──► WS2 (scores) ──► WS5 (report/schemas → upstream)
        │                                        ▲
        └──► WS4 (checks A/B/C/F first) ─────────┤
WS3 (generator) ──► WS4 category D, then E ──────┘
WS6 cleanup: wiring fix early (parallel); PYX last
```

- WS1 is the foundation — nothing else starts before the registry exists.
- WS3 runs parallel to WS2/WS4-early; category D checks need its output to have real fixtures; category E is last
  (needs previous-release machinery + PEP 702 scanning).
- WS5 schema *drafts* can start early (maintainers are waiting on them); the report implementation lands after WS2.

## Risks & Open Questions

1. **Count normalization** — genuinely open; the standard is waiting on our proposal. Wrong choice bakes into a
   normative schema. Mitigate with real-wheel data before committing (WS2).
2. **Sandboxed execution** (checks 015, 035, 036, 040) executes third-party wheel code — needs subprocess isolation,
   timeouts, no-network policy, and a `--no-execute` mode that reports those checks as skipped.
3. **Network-dependent checks** (005, 026, 027, E-category previous-release fetch) need explicit offline semantics:
   skip-and-report, never hang or guess.
4. **Upstream drift while we build**: check definitions are consumed at a pinned SHA; bump deliberately via the sync command.
   Issue #1 (tagged releases) would remove most of this risk — timeline unknown.
5. **Blend question**: our answer to the maintainers' §5 (standardize a declared third number vs vendor territory)
   shapes how much of the 6-layer blend survives.

## Acceptance Criteria (phase-level)

- [ ] All 40 checks implemented with correct MUST/SHOULD, conditional, and skipped/forfeited semantics.
- [ ] Conformance + health scores computed solely from vendored check data; severity never assigned locally.
- [ ] Wheel A/B example reproduces exactly (74 / 95.6 and 74 / 17.6, balanced@1).
- [ ] `miri build` output scores Gold against our own linter.
- [ ] JSON report validates against the drafted `lint-report-v1.json`; every score carries method + profile +
      checklist provenance.
- [ ] `--format pdf` produces the branded report from the JSON data, with the MIRI logo, both scores, per-check
      results, and provenance footer; degrades with a clear message when the `pdf` extra is not installed.
- [ ] `scoring-v1.json` + `lint-report-v1.json` submitted upstream; PYX drafts filed.
- [ ] Zero declarative-only rules: every registered rule either executes or is formally retired.
