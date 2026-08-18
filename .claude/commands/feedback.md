# Feedback Command

## Purpose
Fetch and analyze PR feedback from GitHub for the current branch, then create a structured phase plan document.

## Instructions

1. **Get Current Branch**:
   - Use `git branch --show-current` to identify the current branch

2. **Fetch PR Feedback Using GitHub CLI**:
   - Use the `gh` CLI tool (GitHub CLI) to fetch PR information
   - Commands to use:
     ```bash
     gh pr list --head <branch-name> --json number,title,url
     gh pr view <pr-number> --json reviews,comments,body,title
     ```
The `gh` CLI is available on PATH.

3. **Create Feedback Document**:
   - Create file: `memory-bank/tasks/<branch-name>-PR-feedback.md`
   - Parse all reviews and comments from the PR
   - Extract issues, concerns, and suggestions

4. **Organize by Severity**:
   - **Critical Issues**: Must fix before merge (blockers)
   - **Important Issues**: Should fix before merge (high priority)
   - **Suggestions**: Consider for future (nice-to-have)

5. **Create Phase Plan**:
   - Phase 1: Critical fixes (with time estimates)
   - Phase 2: Important fixes (with time estimates)
   - Phase 3: Future improvements (with time estimates)
   - Phase 4: Technical debt tracking

6. **Include**:
   - Summary statistics (files changed, lines changed)
   - Issues by category (CI/CD, Testing, Documentation, etc.)
   - Architectural suggestions (if any)
   - Recommended next steps
   - Decision points for developer review

## Output Format

The feedback document should include:
- PR metadata (number, URL, branch, status)
- Review summary (who reviewed, when, verdict)
- Issues organized by severity with:
  - Location in code
  - Problem description
  - Impact assessment
  - Recommendations
  - Current status
- Strengths acknowledged by reviewers
- Phase plan with time estimates
- Summary statistics
- Recommended next steps

## Example Usage

When this command is invoked, the assistant should:
1. Check current branch
2. Use `gh pr list` to find PR number
3. Use `gh pr view` to fetch all feedback
4. Parse and organize feedback
5. Create structured markdown document
6. Save to `memory-bank/tasks/<branch-name>-PR-feedback.md`
