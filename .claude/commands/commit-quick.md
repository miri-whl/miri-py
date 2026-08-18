# Quick Commit Command

## Purpose
Fast commit workflow for low-risk changes (documentation, formatting, minor fixes).

## When to Use
Use this command for:
- Documentation updates
- Code formatting changes
- Minor bug fixes (< 10 lines)
- Configuration updates
- Comment improvements
- Type hint additions (non-breaking)

**DO NOT use for:**
- New features
- Significant refactoring
- Breaking changes
- Security fixes
- Database migrations

## Process

### Step 1: Stage Changes
```bash
git add .
```
- Stage all modified, new, and deleted files
- Review what's being committed with `git status`

### Step 2: Run Unit Tests Only
```bash
make test-unit
```

**Requirements:**
- ✅ **Unit tests MUST pass**
- ⚠️ **Integration tests are SKIPPED** (for speed)
- If unit tests fail:
  1. Fix the errors
  2. Re-run tests to verify fixes
  3. If unable to fix → **STOP and ask user** before proceeding

### Step 3: Run Quick Linting
```bash
make lint
```

**Requirements:**
- ✅ **Fix all Ruff (linting) errors**
- ⚠️ **Full QA dashboard is SKIPPED** (for speed)
- If errors are too complex → **STOP and ask user** before proceeding

### Step 4: Create Commit Message
Craft a concise commit message:

**Message Format:**
```
fix/docs/style: Brief description

- What was changed
- Why (if not obvious)
```

**Examples:**
```
docs: Update README with new setup instructions

- Added Poetry installation steps
- Updated configuration examples
```

```
style: Fix formatting in schema_validator.py

- Applied black formatting
- Fixed line length issues
```

```
fix: Correct typo in error message

- Fixed "recieve" -> "receive" in lint report
```

### Step 5: Commit with Hooks
```bash
git commit -m "Your commit message here"
```

**CRITICAL RULES:**
- ✅ **ALWAYS run commit hooks** (default behavior)
- ❌ **NEVER use `--no-verify`** (bypasses hooks)
- Commit hooks verify code quality and prevent buggy commits

## Error Handling

### If Unit Tests Fail:
1. **Stop the commit process**
2. **Fix the failing tests**
3. **Re-run tests to verify**
4. **If unable to fix:** Inform user and ask for guidance
5. **DO NOT skip tests** unless user explicitly requests it

### If Linting Errors:
1. **Fix Ruff errors**
2. **Re-run `make lint`**
3. **If errors are too complex:** Inform user and ask for guidance
4. **DO NOT skip errors** unless user explicitly requests it

### If Commit Hooks Fail:
1. **Fix the issues reported by hooks**
2. **Re-run commit**
3. **DO NOT use `--no-verify`** to bypass hooks
4. Hooks exist to prevent buggy code from being committed

## Summary: Quick Commit Workflow

```
1. git add .
2. make test-unit          → Fix errors or STOP
3. make lint               → Fix errors or STOP
4. Write concise commit message
5. git commit -m "..."      → NEVER use --no-verify
```

## Principles

- ✅ **Fast validation** - Only essential checks
- ✅ **Run hooks** - Never bypass
- ❌ **Never skip** tests or error fixes without user approval
- ❌ **Never commit** buggy or untested code
- 🛑 **Stop and ask** if unable to fix something

## Related Commands

- `/commit` - Full commit workflow (for features)
- `/commit-feature` - Comprehensive validation (for new features)
- `/commit-hotfix` - Expedited workflow (for urgent fixes)

---

**End of Quick Commit Command**
