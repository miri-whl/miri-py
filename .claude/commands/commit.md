# Commit Workflow

**Purpose:** Ensure all code is tested, linted, and verified before committing.

---

## Pre-Commit Checklist

### Step 1: Stage All Changes
```bash
git add .
```
- Stage all modified, new, and deleted files
- Review what's being committed with `git status`

### Step 2: Run Unit Tests
```bash
make test-unit
```

**Requirements:**
- ✅ **ALL unit tests MUST pass**
- ❌ **DO NOT skip failing tests**
- If tests fail:
  1. Fix the errors
  2. Re-run tests to verify fixes
  3. If unable to fix → **STOP and ask user** before proceeding

### Step 3: Run Integration Tests
```bash
make test-integration
```

**Requirements:**
- ✅ **ALL integration tests MUST pass**
- ❌ **DO NOT skip failing tests**
- If tests fail:
  1. Fix the errors
  2. Re-run tests to verify fixes
  3. If unable to fix → **STOP and ask user** before proceeding

### Step 4: Run QA Dashboard (Linting & Type Checking)
```bash
make qa-dashboard
```

**Requirements:**
- ✅ **Fix all Ruff (linting) errors**
- ✅ **Fix all MyPy (type checking) errors**
- ❌ **DO NOT skip errors**
- If errors are too complex → **STOP and ask user** before proceeding

### Step 5: Update Phase Plan Progress (if applicable)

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
   - Add/update progress percentage if documented (e.g., `Progress: 45%` → `Progress: 50%`)
   - Add completion notes with date and what was accomplished
3. **Save the updated phase plan file**
4. **Stage the updated file:**
   ```bash
   git add memory-bank/tasks/<phase-plan-file>.md
   ```

**If no phase plan exists:**
- ✅ **Skip this step** - Continue to Step 6

**Requirements:**
- ✅ **Only update if tests passed and QA dashboard is clean**
- ✅ **Be accurate** - Don't mark tasks complete unless they're actually done
- ✅ **Include relevant details** - What was completed, any blockers encountered
- ❌ **DO NOT inflate progress** - Honest tracking is more valuable

**Example Updates:**
```markdown
**Status:** Phase 1 In Progress → Phase 1 Complete (2025-01-28)
**Progress:** 25% → 30%

### Tasks:
- [x] Task 1 - Completed: Fixed metadata extraction layer (2025-01-28)
- [x] Task 2 - Completed: Updated all callers (2025-01-28)
- [ ] Task 3 - Next up
```

---

## Commit Creation

### Step 6: Create Commit Message

Craft a clear commit message that describes:
- **What was fixed/added/changed**
- **Why the change was made** (if fixing a bug/problem)
- **Whether tests were added/updated**

**Message Format:**
```
feat/fix/refactor: Brief description

- Detailed change 1
- Detailed change 2
- Added/updated tests for X
- Fixed bug Y (if applicable)
```

### Step 7: Commit with Hooks

```bash
git commit -m "Your commit message here"
```

**CRITICAL RULES:**
- ✅ **ALWAYS run commit hooks** (default behavior)
- ❌ **NEVER use `--no-verify`** (bypasses hooks)
- Commit hooks verify code quality and prevent buggy commits

---

## Error Handling

### If Tests Fail:
1. **Stop the commit process**
2. **Fix the failing tests**
3. **Re-run tests to verify**
4. **If unable to fix:** Inform user and ask for guidance
5. **DO NOT skip tests** unless user explicitly requests it

### If Linting/Type Errors:
1. **Fix Ruff/MyPy errors**
2. **Re-run `make qa-dashboard`**
3. **If errors are too complex:** Inform user and ask for guidance
4. **DO NOT skip errors** unless user explicitly requests it

### If Commit Hooks Fail:
1. **Fix the issues reported by hooks**
2. **Re-run commit**
3. **DO NOT use `--no-verify`** to bypass hooks
4. Hooks exist to prevent buggy code from being committed

---

## Summary: Commit Workflow

```
1. git add .
2. make test-unit          → Fix errors or STOP
3. make test-integration → Fix errors or STOP
4. make qa-dashboard        → Fix errors or STOP
5. Update phase plan        → Update progress in memory-bank/tasks (if exists)
6. Write commit message
7. git commit -m "..."      → NEVER use --no-verify
```

---

## Principles

- ✅ **Test everything** before committing
- ✅ **Fix all errors** before committing
- ✅ **Run hooks** (never bypass)
- ❌ **Never skip** tests or error fixes without user approval
- ❌ **Never commit** buggy or untested code
- 🛑 **Stop and ask** if unable to fix something

---

**End of Commit Workflow**
