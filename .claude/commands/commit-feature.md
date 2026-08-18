# Feature Commit Command

## Purpose
Comprehensive commit workflow for feature development and significant changes.

## When to Use
Use this command for:
- New features
- Significant refactoring
- Major functionality changes
- Breaking changes
- Database migrations
- API changes

**DO NOT use for:**
- Documentation updates (use `/commit-quick`)
- Minor fixes (use `/commit-quick`)
- Urgent production fixes (use `/commit-hotfix`)

## Process

### Step 1: Stage All Changes
```bash
git add .
```
- Stage all modified, new, and deleted files
- Review what's being committed with `git status`

### Step 2: Run Full Test Suite
```bash
make test-unit
make test-integration
```

**Requirements:**
- ✅ **ALL unit tests MUST pass**
- ✅ **ALL integration tests MUST pass**
- ❌ **DO NOT skip failing tests**
- If tests fail:
  1. Fix the errors
  2. Re-run tests to verify fixes
  3. If unable to fix → **STOP and ask user** before proceeding

### Step 3: Run Complete QA Dashboard
```bash
make qa-dashboard
```

**Requirements:**
- ✅ **Fix all Ruff (linting) errors**
- ✅ **Fix all MyPy (type checking) errors**
- ❌ **DO NOT skip errors**
- If errors are too complex → **STOP and ask user** before proceeding

### Step 4: Update Phase Plan Progress
**Purpose:** Keep phase plan documentation current with actual progress

**Check for active phase plan:**
```bash
# Find phase plan files in memory-bank/tasks
ls memory-bank/tasks/*.md memory-bank/tasks/*/*.md 2>/dev/null | grep -E "(phase|task)" | head -5
```

**If a phase plan exists:**
1. **Open the phase plan file** (e.g., `memory-bank/tasks/phase-*.md`)
2. **Update progress indicators:**
   - Update task checkboxes `[ ]` → `[x]` for completed tasks
   - Update phase status (e.g., `Status: Planning` → `Status: In Progress` or `Status: Phase X Complete`)
   - Add/update progress percentage if documented
   - Add completion notes with date and what was accomplished
3. **Save the updated phase plan file**
4. **Stage the updated file:**
   ```bash
   git add memory-bank/tasks/<phase-plan-file>.md
   ```

**If no phase plan exists:**
- ✅ **Skip this step** - Continue to Step 5

### Step 5: Verify No Breaking Changes
Check for:
- API contract changes
- Database schema changes
- Configuration format changes
- Dependency updates
- Migration requirements

If breaking changes exist:
- Document in commit message
- Update migration notes
- Update documentation

### Step 6: Create Detailed Commit Message
Craft a comprehensive commit message:

**Message Format:**
```
feat/fix/refactor: Brief description

## Overview
High-level summary of what this feature accomplishes.

## Changes
- Detailed change 1
- Detailed change 2
- Detailed change 3

## Testing
- Added/updated tests for X
- Integration tests passing
- Coverage: X%

## Breaking Changes (if any)
- What changed
- Migration steps required
- Impact assessment

## Related
- Closes #issue-number
- Related to #pr-number
```

### Step 7: Commit with Hooks
```bash
git commit -m "Your commit message here"
```

**CRITICAL RULES:**
- ✅ **ALWAYS run commit hooks** (default behavior)
- ❌ **NEVER use `--no-verify`** (bypasses hooks)
- Commit hooks verify code quality and prevent buggy commits

## Error Handling

### If Tests Fail:
1. **Stop the commit process**
2. **Fix the failing tests**
3. **Re-run tests to verify**
4. **If unable to fix:** Inform user and ask for guidance
5. **DO NOT skip tests** unless user explicitly requests it

### If QA Errors:
1. **Fix Ruff/MyPy errors**
2. **Re-run `make qa-dashboard`**
3. **If errors are too complex:** Inform user and ask for guidance
4. **DO NOT skip errors** unless user explicitly requests it

### If Commit Hooks Fail:
1. **Fix the issues reported by hooks**
2. **Re-run commit**
3. **DO NOT use `--no-verify`** to bypass hooks

## Summary: Feature Commit Workflow

```
1. git add .
2. make test-unit          → Fix errors or STOP
3. make test-integration → Fix errors or STOP
4. make qa-dashboard        → Fix errors or STOP
5. Update phase plan        → Update progress (if exists)
6. Verify breaking changes  → Document if any
7. Write detailed commit message
8. git commit -m "..."      → NEVER use --no-verify
```

## Principles

- ✅ **Comprehensive validation** - All checks must pass
- ✅ **Documentation** - Update phase plans and docs
- ✅ **Breaking changes** - Must be documented
- ✅ **Run hooks** - Never bypass
- ❌ **Never skip** tests or error fixes without user approval
- ❌ **Never commit** buggy or untested code
- 🛑 **Stop and ask** if unable to fix something

## Related Commands

- `/commit-quick` - Fast commits for small changes
- `/commit-hotfix` - Expedited workflow for urgent fixes
- `/commit` - Standard commit workflow

---

**End of Feature Commit Command**
