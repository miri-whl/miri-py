# Proposal: First Tranche of MIRI-PYX Extension Checks

*Proposal Version: 0.1-draft*
*Status: Draft — submitted for miri-standard discussion*
*Created: 2026-08-19*
*From: the miri-py implementation team*

## Abstract

The `MIRI-PYX-` namespace was reserved with the scoring-model response (§3.3): weight-0, health-only quality checks
with a versioned promotion rule into the conformance namespace. This proposal activates it with a first tranche of
eight checks, distilled from the 41 legacy quality rules miri-py earmarked as extension candidates during its rule
migration. Each is proposed in check-v1 terms so the committee can assign severities and units by editing, not
translating. All carry `weight: 0` and contribute only to the health score.

## Proposed Checks

| ID | Name | Suggested severity / unit | What it verifies |
|---|---|---|---|
| MIRI-PYX-001 | Wheel size reasonable | LOW / the wheel archive | The wheel is not pathologically large for its content class (vendored data belongs in extras) |
| MIRI-PYX-002 | License clarity | MINOR / the license declaration | SPDX-valid license expression; license file present; metadata and file agree (PEP 639) |
| MIRI-PYX-003 | Changelog present and structured | MINOR / the changelog | A changelog exists and follows a recognizable keep-a-changelog structure |
| MIRI-PYX-004 | Dependency bounds hygiene | MINOR / each offending requirement | No unpinned (`*`) and no needlessly exact (`==`) runtime requirements |
| MIRI-PYX-005 | Known-vulnerability scan | HIGH / each affected dependency | Dependencies resolve clean against the artifact's **declared `advisory_sources`** — never a hardcoded database (binding rule from response §3.3) |
| MIRI-PYX-006 | Static security lint | MEDIUM / each finding | No high-confidence dangerous patterns in shipped code (bandit-class findings) |
| MIRI-PYX-007 | Docstring coverage | LOW / each undocumented public interface | Public API carries docstrings (agents read them; population: all public interfaces in sdk-manifest) |
| MIRI-PYX-008 | Service API spec quality | MINOR / the API specification | For packages fronting services: OpenAPI spec present, versioned, with error responses documented |

Deliberately excluded from this tranche: style/layout opinions (line length, src-layout, naming) — internal linter
territory, not ecosystem signal — and anything already covered by a conformance check.

## Semantics Confirmed

- `weight: 0`; outcomes appear in reports and violations feed the health score under the declared profile.
- Severity and violation/population units are committee-assigned in the definition files, exactly as for conformance
  checks; the suggestions above are starting points.
- Requirements field applies unchanged (005 needs `network`; 006/007 are static; 008 static).
- Promotion into `MIRI-PY-` is a weight-table change under the versioned-redistribution rule — never silent.

## What miri-py Commits To

Reference implementations for all eight within one release of the definitions shipping (007 and parts of 002/003/004
already exist in our legacy validators and map directly), with PYX outcomes rendered in `miri score`'s report
surfaces as a separate, clearly-labeled section that never affects the conformance number.

---

*Prepared by the miri-py team. Companion documents: the blend-aggregate answer and the pending scoring/report schema
drafts.*
