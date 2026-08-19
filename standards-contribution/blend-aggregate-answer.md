# Answer: The Blended-Aggregate Question

*Answer Version: 0.1-draft*
*Status: Draft — miri-py's production view, requested by the scoring-model response §5*
*Created: 2026-08-19*
*From: the miri-py implementation team*

## The Question

The maintainers' response to the two-score proposal asked: should the standard define *any* aggregate above the two
scores — a "blended" third number — or is that permanently implementation territory? Their instinct was the latter,
with the caveat that if production experience says operators demand a single dial, the standard should standardize its
declaration format ("no naked blends") rather than pretend it will not exist.

## Our Answer: No Third Number — and Our Production Experience Is the Evidence

miri-py is the cautionary tale the question is asking about. Before the two-score model, our linter's headline number
was a six-layer weighted blend (packaging 15%, external tools 15%, Miri compliance 25%, quality 20%, best practices
15%, changelog 10%) reduced by a severity-bucketed penalty. It looked authoritative. In practice:

1. **Nobody could say what it meant.** A 62 could be excellent packaging with missing metadata, or complete metadata
   on a broken wheel. Every consumer question ("can I gate CI on it?", "is 70 good?") required explaining the blend —
   at which point the consumer wanted the components, not the blend.
2. **The weights were unfalsifiable.** Why is quality 20% and changelog 10%? No answer survives scrutiny, because
   there is no ground truth an aggregate of unlike quantities can be validated against. Conformance has ground truth
   (the checklist); health has ground truth (violations × committee severities). Their weighted average has none.
3. **It actively hid conformance failures.** A critical structural failure could be averaged away by strong quality
   layers — the exact hole the MUST-gate closed. Any blend that includes conformance re-opens it by construction.

The two scores answer every operator question we have actually met: gate on `is_conforming` or a conformance
threshold; track health for trend and triage; rank size-adjusted with report-level density. In months of production
use of the blend, no consumer decision was ever *improved* by the single dial — it was tolerated until someone asked
what it meant.

## Disposition of Our Own Blend

Consistent with this answer, miri-py is retiring the blend from anything standard-facing: it survives only inside the
legacy `miri lint` pipeline as an explicitly vendor-labeled diagnostic, is absent from `miri score`, the
lint-report-v1 output, and the PDF report, and is scheduled for removal with the legacy pipeline. Standard-conformant
surfaces carry exactly two scores, always with their declarations.

## The "No Naked Blends" Fallback

Should another implementation ship an aggregate anyway, we support the fallback the maintainers sketched: a blend MAY
exist only as a *declared* vendor metric — named, versioned, formula published, and structurally separate from the two
standard scores in any report (never in the `scores` object of lint-report-v1). We would rather the standard say this
one sentence than define a blend; a section reserved for vendor extensions in a future lint-report minor version would
be the natural home.

---

*Prepared by the miri-py team. This closes the last open item from the scoring-model exchange.*
