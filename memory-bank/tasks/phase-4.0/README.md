# Phase 4.0: Standards Alignment — Checklist, Alerts, and the Two-Score Model

**Status**: 🔨 IN PROGRESS — ~97% complete; engineering wrapped, remaining items user-gated (WS7 deferred; see Progress below)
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
| WS2 Two-score engine | 15% | ~95% | 🔨 Annex methods (exponential-decay/tiered-penalty/risk-weighted) implemented on committee severities, declared with parameters via --method; only legacy-pipeline code removal remains |
| WS3 Generator (lifecycle, PEP 702) | 15% | 100% | ✅ Complete: init wired + scaffolds, suffix defaulted off, fresh-project loop at the offline ceiling (89 Silver) |
| WS4 The 40 checks | 35% | 100% | ✅ Complete: all 40 bound; 034 via two-deep --previous-release chain; full-capability fixture 98 GOLD |
| WS5 Report format + schemas + PDF | 12% | ~90% | 🔨 Schemas, report builder, `miri score` CLI (Rich/JSON/PDF), branded PDF done; remaining: submit schemas upstream |
| WS6 Cleanup + PYX namespace | 8% | ~90% | 🔨 + dead-code audit: OpenAPI validator/generator (878 lines, zero refs) and stale self miri-metadata deleted; miri build was a THIRD coming-soon stub — real implementation wired (context fixed, build dep added), one-command build→enhance verified at 89 Silver; vulture caught --previous-release parsed-but-unwired (fixed + regression test). Legacy-pipeline removal deferred |
| WS7 Report enrichment + check docs | follow-on | 60% | 🔨 Done from current YAML fields: section-score graph (Rich/PDF/JSON `sections`), violation cards with why/fix/target-state, docs links by URL convention (`docs_base_url` in report). Remaining: upstream `fix_example`/`docs_url` YAML fields, standards GitHub Pages site, code-level fix samples in cards (see §7) |
| **Overall** | 100% | **~98%** | Engineering wrapped; remaining: parked upstream submissions (user's go), legacy-pipeline removal (user's call), WS7 YAML expansion (upstream-gated) |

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
- [x] **Conflicting vocabulary retired**: the unused EXCELLENT/GOOD/FAIR/POOR thresholds and COMPLIANCE_LEVEL_*
  names deleted from `constants/scoring.py`. The substring severity bucketing remains inside the legacy pipeline
  only, explicitly vendor-labeled per the blend answer — it leaves with the legacy pipeline's eventual removal.
- [x] **Blend disposition** (position documented in `standards-contribution/blend-aggregate-answer.md`; code
  retirement deferred with the legacy pipeline): the 6-layer weighted blend becomes an explicitly vendor-labeled diagnostic (or is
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
- [x] **Wire into generation**: the dogfood loop (`miri generate` → build → enhance → `miri score`) found and
  fixed the critical gaps: generator now writes **agent-metadata/** (was the pre-standard `miri-metadata/` — output
  scored zero on categories B/D), lifecycle wired into the CLI generate flow, schema-invalid complexity vocabulary
  aligned (`beginner/intermediate/advanced`), discovery module (`_miri.py` + guarded __init__ import) generated per
  spec §6.1, and `core/wheel_enhancer.py` injects AGENT_EXAMPLES.json into dist-info RECORD-coherently from
  `miri build`. Result: a demo project scores **89 Silver, conforming, health 100** offline+execute.
- [x] `miri init` fixed and completed: the unified CLI command was a "coming soon" stub — now wired to the real
  implementation (with a project_path parameter); docs stubs (api_reference + troubleshooting) scaffold for every
  template; legacy miri-metadata references replaced. Fresh `miri init` → `generate` → build → enhance → score =
  **89 Silver, conforming, health 100** — the offline+execute ceiling (the missing 11 points are network/prev-release).
- [x] `-miri-` suffix now defaults OFF (PEP 427-invalid build tag; Miri-ness is detectable from wheel content,
  which is the standard's own mechanism). Remains available opt-in with a warning in the help text.
- [x] CLI exit-code sweep: seven command wrappers returned bools (click: `return True` = exit 1, `return False` =
  exit 0 on errors!) — all converted to proper exit semantics.
- [ ] SBOM generation is **out of scope** (auditwheel ≥6.5.0 territory); we only *detect and validate* in WS4.

**Exit criteria**: `miri build` output passes MIRI-PY-018/019/020/021/023 and 029 against our own linter.

## Workstream 4: Implement the 40 Checks

Implementation classes keyed by check ID, consuming the WS1 registry. Grouped by checklist category with current
coverage noted:

### A. Packaging Baseline (001–005) — 3 of 5 live
- [x] 001–003 implemented natively in `checks/implementations.py` (structure/RECORD coherence, core-metadata +
  PEP 503 name coherence, PEP 440 scheme) over the shared `WheelContext`.
- [x] 004: WHEEL Generator-header heuristic (known declarative backends pass; ambiguous generators get the
  benefit of the doubt; absent header fails). Full source-tree verification remains a future --project-dir mode.
- [x] 005: live PEP 740 lookup against the PyPI integrity API under `--network` (404 = no attestations);
  skips via the requirements field offline.

### B. Agent Metadata Core (006–013) — 7 of 8 live
- [x] 006–008, 010: presence + schema validation reading straight out of the wheel (`WheelContext` supersedes the
  `_find_metadata_file` TODO); violations counted per schema error.
- [x] 009: conditional — validates when present; absent → condition-not-applicable (non-initial not determinable
  offline).
- [x] 011: `generated_at` parses and does not postdate the newest archive member beyond clock-skew tolerance.
- [x] 012: `sdk_version` coherence per metadata file (replaces the `_check_cross_file_consistency` stub).
- [x] 013: strict RFC 8259 parse (NaN/Infinity rejected), population = JSON file count per committee unit.

### C. Examples (014–017) — 3 of 4 live
- [x] 014: quickstart presence; 016: index↔disk coherence both directions (one violation per mismatch);
  017: error-handling via AST (passes when any example demonstrates it; per-example violations otherwise).
- [x] 015: sandbox execution (`checks/sandbox.py` + `implementations/execution.py`): compile + run each example
  in a subprocess with hard timeout and socket-level network block; credential-requiring examples compile-only per
  the check's wording; population from the committee unit.

### D. Identity & Security (018–027) — 8 of 10 live (18 of 25 pts)
- [x] 018–023 implemented: lifecycle schema validation, purl↔METADATA coherence (PEP 503-aware), registry/advisory/
  update_check well-formedness ("reachable-by-construction", never probed), and the private-vs-public-OSV rule.
- [x] 024/025 implemented: binary-component detection (.so/.pyd/.dylib/.dll) gates the PEP 770 SBOM requirement;
  component purls validated when SBOMs present; pure-Python wheels skip with full weight.
- [x] 026/027: live under `--network` — VEX document verification (OpenVEX/CycloneDX markers) and
  security-policy presence + resolvability; http(s)-only scheme validation on all metadata-supplied URLs.

### E. Deprecation & Lifecycle Coherence (028–035) — 5 of 8 live (16 of 25 pts)
- [x] 028: inventory entries ↔ source markers (wheel-source AST scan via the WS3 scanner), and marker messages must
  name replacement + removal version.
- [x] 029: every marker appears in the deprecations inventory (reverse direction).
- [x] 031: replacements resolve against sdk-manifest api_index (dotted-tail aware); empty replacements unresolvable.
- [x] 032: removal_version parses and exceeds the current release (PEP 440).
- [x] 033: support.status enum; deprecated/eol require a successor purl.
- [x] 035: runtime DeprecationWarning probe per marker in-sandbox (a fake silent `deprecated` decorator is
  caught; real typing_extensions markers pass).
- [x] 030: silent-removal detection via `--previous-release <wheel>` (prior vs current api_index diff against
  the prior deprecations inventory); update_check auto-fetch remains a future network extension.
- [x] 034: grace period via a two-deep `--previous-release` chain — removals must have been deprecated across
  both prior releases; a single prior forfeits honestly. **All 40 checks are now bound.**

### F. Discovery & Degradation (036–040) — 3 of 5 live
- [x] 037 (docs with api_reference + troubleshooting), 038 (TEMPLATES coherence + placeholders; skips when no
  templates), 039 (prompt-templates structure when present).
- [x] 036: the seven spec §6.1 discovery functions probed in-sandbox (importable, callable, coherent returns).
- [x] 040: strip-copy degradation — agent-metadata/examples/templates and Miri dist-info files removed, package
  must still import.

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
- [x] **Implement the report** as a CLI command: `miri score <wheel>` runs all 40 checks and renders a
  category-grouped Rich table (check IDs, levels, weights, per-check detail) with the two-score summary panel and
  provenance footer; `--format json` emits schema-validated lint-report-v1 (stdout or `-o` file); `--profile`
  selects the versioned health profile; exit code 1 on non-conformance for CI gating.
- [x] **Branded PDF report** (`miri score --format pdf`, `checks/pdf_report.py`): Jinja2 HTML template →
  headless Chrome (`checks/chrome_pdf.py`, pattern from arghos: binary discovery incl. MIRI_CHROME override,
  throwaway profile, size-stable polling) — zero Python rendering deps, zero system libraries; clear hint when no
  browser is found. (WeasyPrint approach dropped: it required brew-installed Pango.)
  Logo packaged into the wheel (`src/miri_py/assets/`); score cards with band colors, MUST-failure banner,
  per-category check tables, violations paired with committee `suggested_fix` strings, provenance footer.
  The lint-report-v1 JSON is the single data source — the renderer only decorates it with committee presentation
  strings (names, categories, fixes), never recomputes numbers.
- [ ] Respond on [miri-standard#1](https://github.com/miri-whl/miri-standard/issues/1) once the vendored-mirror bridge
  lands; offer the tier-2 CI workflow (generate + validate + attach release assets).

## Workstream 6: Cleanup & Extension Namespace

- [x] **Rule-engine wiring gap resolved by formal retirement**: 118 of 134 declared rules were phantoms (validator
  classes never existed; no check_type configs to rebind against). All 118 deleted — conformance coverage lives in
  the native checks, quality-signal value in the PYX proposal, dispositions in git history. The 16 executing rules
  (FILE/WHL/MIRI families) survive with mapping intact. Rebinding was evaluated and rejected: authoring ~38 configs
  for a pipeline scheduled for retirement, already superseded by MIRI-PY-001.
- [x] **Profile files** pruned of all references to retired and never-existent codes.
- [x] **PYX proposals drafted** (`standards-contribution/pyx-extension-checks-proposal.md`): first tranche of
  eight weight-0 checks in check-v1 terms, advisory_sources routing honored for the vulnerability scan; submission
  awaits the user's go alongside the other parked documents.
- [ ] **Docs**: QUICKSTART/README/mkdocs updated for the two-score model; `standards-contribution/` docs marked
  superseded where upstream has absorbed them.

---

## Workstream 7: Report Enrichment & Check Documentation (scheduled LAST — after WS1–6)

**Motivation (user review of the first PDFs):** the reports say *what* failed but not *how to fix it*. A violation
row plus a one-line `suggested_fix` is not enough for a developer meeting the standard for the first time — they need
a worked example (small before/after sample), the reasoning behind the check, and somewhere authoritative to read
more. The fix spans both repos: the check definitions must carry richer remediation content, and every report surface
must render it.

### 7.1 Upstream: enrich check-v1 (coordinate with the standards team)

The definitions today carry `short_description`, `long_description`, `examples.violation` / `examples.compliant`
(one-line prose), `suggested_fix` (one line), and `references`. Propose adding a **`remediation`** block:

```yaml
remediation:
  summary: One-sentence fix (today's suggested_fix moves here)
  steps:                     # ordered, human-actionable
    - Add examples/quickstart.py demonstrating the primary flow
    - Regenerate AGENT_EXAMPLES.json (miri generate does this)
  sample:                    # SMALL before/after code sample, renderable in reports
    before: |
      # examples/ directory absent
    after: |
      # examples/quickstart.py
      from pkg import main_api
      ...
  rationale: In-depth "why this check exists" write-up (multi-paragraph markdown)
docs_url: https://miri-whl.github.io/miri-standard/checks/MIRI-PY-014   # stable per-check page
```

Notes for the ask: `rationale` is the long-form content the **GitHub Pages site** is generated from — same
schema-as-data rule as everything else (one YAML → the site page AND the linter's report content, never two sources).
`docs_url` could alternatively be a derivable convention (`<pages-root>/checks/<ID>`) declared once — propose both,
let the committee pick. All additions are optional fields → backward compatible; our sync/model layer picks them up
the way `population_unit` and `requirements` did.

### 7.2 Standards team: the GitHub Pages site (their build, our support)

- One page per check, generated from the YAML: what it verifies, the rationale, the remediation walkthrough,
  violation/compliant samples, references, version history (`added_in`/`withdrawn_in`).
- Stable URLs are the contract — reports deep-link to them, so the URL scheme must be versioned-stable like check IDs.
- We contribute: the page generator can reuse our loader/models; offer it upstream alongside the tier-2 CI workflow
  from the artifact-publishing ask (miri-standard#1 — Pages hosting strengthens that case too).

### 7.3 Our reports: render the remediation content everywhere

- [ ] **PDF**: each violation entry grows from one fix-line to a remediation card — steps, the small before/after
  sample (syntax-styled), and a "Read more" deep link to the check's page. Keep it *small*: sample capped at a few
  lines; the depth lives on the site.
- [ ] **Rich console**: `--explain` (or on-failure default) renders steps + docs link per failed check; sample shown
  under `--explain` only, to keep default output scannable.
- [ ] **JSON (lint-report-v1)**: pass `docs_url` through per outcome (schema minor bump); remediation content itself
  is NOT duplicated into the report — the report links, the definitions carry.
- [ ] **Model layer**: `CheckDefinition` gains the optional `remediation`/`docs_url` fields on resync; PDF/Rich
  renderers consume them with graceful fallback to today's `suggested_fix` while upstream data is incomplete.
- [ ] **Interim quick win** (needs no upstream change): today's `examples.compliant` one-liners are already vendored
  but unrendered — show them in the PDF violation cards now as "what conforming looks like".

### 7.4 Sequencing & dependencies

Scheduled after WS1–6 completion (user decision: "after we are done with everything, go back and update the
reports"). Hard dependency: 7.1's upstream acceptance before 7.3 lands fully (except the interim quick win). The
Pages URL scheme must be settled before `docs_url` values ship in definitions.

### 7.5 Acceptance additions (extend the phase-level list)

- [ ] A failing check's PDF entry shows: steps, a small before/after sample, and a working deep link to that check's
      page on the standards site.
- [ ] `--explain` output for any failed check answers "why does this check exist?" without leaving the terminal.
- [ ] No remediation prose is authored in miri-py — every rendered word traces to the committee's YAML.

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
- [x] `--format pdf` produces the branded report from the JSON data, with the MIRI logo, both scores, per-check
      results, and provenance footer; degrades with a clear message when the `pdf` extra is not installed.
- [ ] `scoring-v1.json` + `lint-report-v1.json` submitted upstream; PYX drafts filed.
- [ ] Zero declarative-only rules: every registered rule either executes or is formally retired.
