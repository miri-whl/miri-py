# Generate PR Message

## Task

Generate a comprehensive PR message by analyzing all commits in the current branch that are not in the base branch (typically `main` or `origin/main`).

## Process

1. **Identify the branch and base branch**
   - Get the current branch name: `git branch --show-current`
   - Determine the base branch (usually `origin/main` or `main`)
   - Verify branch exists: `git --no-pager log origin/main..HEAD --oneline | cat`

2. **Analyze commit messages and changes**
   - Review all commit messages: `git --no-pager log origin/main..HEAD --format="%s" | cat`
   - Get detailed commit info: `git --no-pager log origin/main..HEAD --format="%h %s%n%b" | cat`
   - Analyze file changes: `git --no-pager diff origin/main..HEAD --stat | cat`
   - Get commit count: `git --no-pager log origin/main..HEAD --oneline | wc -l`
   - Group related commits by theme/feature
   - Identify the main changes and improvements

   **Note**: Always use `git --no-pager` or pipe to `cat` to prevent interactive pager from opening

3. **Generate PR message**
   - Create a well-structured PR description
   - Include:
     - **Title/Summary**: Clear, concise overview (can use emoji for visual appeal)
     - **Overview**: High-level summary of what the PR accomplishes
     - **Statistics**: Commit count, files changed, insertions/deletions
     - **Major Features**: Group by theme with Problem/Solution format
     - **Bug Fixes**: List of fixed issues with context
     - **Code Quality Improvements**: Type safety, constants, testing, documentation
     - **Migration Notes**: For developers and operators (if applicable)
     - **Testing**: Test status and coverage notes
     - **Documentation**: New or updated documentation
     - **Related Issues**: Links to related issues (if applicable)
     - **Checklist**: Pre-merge checklist items
     - **Reviewers**: Special attention areas (if applicable)

4. **Save output**
   - Write the PR message to `.tmp/PR_MESSAGE.md`
   - Ensure the `.tmp` directory exists before writing
   - Use proper Markdown formatting with:
     - Clear section headings (##, ###)
     - Bullet points for lists
     - Code blocks for code examples
     - Emoji for visual organization (✅, 🚀, 🐛, 📊, etc.)

5. **Notify completion**
   - Confirm when the file has been created
   - Provide the full path to the generated file
   - Optionally show a preview of the first few lines

## Requirements

- **Non-interactive**: Do not require user interaction with the shell
  - **Critical**: All git commands must use `git --no-pager` or pipe to `cat` to prevent pager from opening
  - Never use commands that would open `less`, `more`, or other interactive pagers
- **Automatic**: Detect branch and base branch automatically
- **Structured**: Use clear Markdown formatting with sections
- **Comprehensive**: Cover all significant changes from commit history
- **Professional**: Suitable for GitHub PR descriptions
- **Detailed**: Include file paths, commit hashes, and technical context where relevant

## Output Format

The PR message should be professional, clear, and suitable for GitHub PR descriptions.

**Example Structure:**
```markdown
# 🚀 Feature Name or Summary

## Overview
Brief description of what this PR accomplishes.

## 📊 Statistics
- X commits
- Y files changed: Z insertions(+), W deletions(-)
- All tests passing

## 🏗️ Major Features
### 1. Feature Name
**Problem**: What problem does this solve?
**Solution**: How does this solve it?
**Key Changes**: Bullet list of changes
**Files Added/Modified**: List relevant files
**Benefits**: What value does this provide?

## 🐛 Bug Fixes
### Fix 1: Issue Name
- **Issue**: Description
- **Fix**: How it was fixed
- **Commit**: commit hash

## ✅ Testing
- Unit tests passing
- Integration tests passing
- QA dashboard checks passing

## 📚 Documentation
- Updated architecture docs
- Added new guides
```

**Styling Guidelines:**
- Use emoji sparingly for section headers (🚀, 🏗️, 🐛, ✅, 📊, 📚)
- Use code formatting for file paths, function names, and code examples
- Use **bold** for emphasis on important terms
- Use bullet points for lists
- Include commit hashes for reference (optional)
- Keep line length reasonable (wrap at ~100 characters)

## Notes

- This command should analyze actual code changes, not just commit messages
- Group related commits together even if they're scattered in the commit history
- Focus on **what** changed and **why**, not just **how**
- Include migration notes if there are breaking changes or significant API changes
- Reference the generated PR message in `.tmp/PR_MESSAGE.md` as a template
