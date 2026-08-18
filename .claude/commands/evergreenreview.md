# evergreen review

PATTERN EXTRACTION PROTOCOL

Read docs/development/cursor_experts/README.md first for full context, then:

1. REFLECT: What did we build/solve/decide in this session?

2. IDENTIFY PATTERNS (not status):
   ✅ What approach could others reuse?
   ✅ What architectural decision needs documenting?
   ✅ What technique worked well?
   ❌ NOT: "We finished X" or "We integrated Y"

3. MATCH TO EXPERT DOC:

   - Integration technique → docs/cursor_expert/sdk/sdk-integration-patterns.md
   - Architectural decision → docs/cursor_expert/architecture/architecture-decisions.md (ADR)
   - System pattern → docs/cursor_expert/architecture/systemPatterns-frontend.md
   - Testing approach → docs/cursor_expert/testing/testing-strategies.md
   - CI/CD improvement → docs/cursor_expert/devops/github-actions-patterns.md
   - Gotcha/insight → docs/cursor_expert/TIL.md
   - et cetera

4. PROPOSE SPECIFIC UPDATES:
   Format: "Add [Pattern Name] to \[doc\]: [what it does]"
   Include code examples and explain when to use it.

QUALITY CHECK:

- Is this evergreen (relevant in 6 months)? 🌲
- Is this reusable (applies to other scenarios)?
- Is this a HOW pattern (not WHAT status)?
- Is this specific enough to implement?
- Is this really worthy of taking the time to document?
- Do the evergreen docs lack info on this pattern?
- Are these evergreen patterns that don't already exist in the evergreen docs?

If all YES → propose the documentation update!
