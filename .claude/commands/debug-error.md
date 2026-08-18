# Debug Error Command

## Purpose
Comprehensive error analysis and debugging assistance.

## When to Use
Use this command when:
- Encountering runtime errors
- Tests are failing
- Getting unexpected behavior
- Need to understand error root cause
- Want to find similar errors in codebase

## Process

### Step 1: Parse Error Information
Extract from error message:
- **Error Type:** Exception class name
- **Error Message:** Human-readable message
- **Stack Trace:** File paths and line numbers
- **Context:** Function/method where error occurred

### Step 2: Analyze Error Location
- Read the file where error occurred
- Understand the code context
- Identify the failing line
- Check related code (callers, callees)

### Step 3: Find Similar Errors
Search codebase for:
- Similar error patterns
- Same exception types
- Related error handling
- Historical fixes for similar issues

### Step 4: Check Recent Changes
- Review recent commits affecting error location
- Check git blame for recent modifications
- Identify what changed that might cause error
- Review related PRs or issues

### Step 5: Root Cause Analysis
Determine:
- **Direct Cause:** What directly triggered the error
- **Underlying Cause:** Why the code reached this state
- **Contributing Factors:** Related issues that enabled the error

### Step 6: Suggest Fixes
Provide:
- **Quick Fix:** Immediate solution (if straightforward)
- **Proper Fix:** Long-term solution
- **Prevention:** How to avoid similar issues
- **Testing:** How to verify the fix

### Step 7: Implement Fix (if straightforward)
If the fix is clear and low-risk:
- Implement the fix
- Add/update tests
- Verify the fix works
- Document the change

## Error Analysis Template

```markdown
# Error Analysis: [Error Type]

## Error Details
- **Type:** [Exception class]
- **Message:** [Error message]
- **Location:** [file:line]
- **Function:** [function/method name]

## Stack Trace Analysis
1. [File:Line] - [Function] - [What happened]
2. [File:Line] - [Function] - [What happened]
3. [File:Line] - [Function] - [Root cause]

## Root Cause
[Detailed explanation of why this error occurred]

## Similar Errors Found
- [File:Line] - Similar pattern, fixed in [commit]
- [File:Line] - Related issue, resolved by [method]

## Recent Changes
- [Commit hash] - Modified [file] - [What changed]
- [PR #] - Changed [component] - [Impact]

## Suggested Fixes

### Quick Fix (if applicable)
```python
# Before
[problematic code]

# After
[fixed code]
```

### Proper Fix
[Long-term solution explanation]

### Prevention
[How to prevent similar issues]

## Implementation
[If implementing fix, show the changes]
```

## Examples

### Example 1: Runtime Error
```
User: /debug-error
[Pastes error message]
Assistant: [Analyzes error, finds root cause, suggests fix]
```

### Example 2: Test Failure
```
User: /debug-error
[Pastes test failure output]
Assistant: [Analyzes test, finds issue, fixes and verifies]
```

### Example 3: Import Error
```
User: /debug-error
ModuleNotFoundError: No module named 'miri_py'
Assistant: [Finds import issue, checks dependencies, suggests fix]
```

## Common Error Patterns

### Import Errors
- Missing dependencies
- Wrong import paths
- Package not installed
- Python path issues

### Type Errors
- Missing type hints
- Type mismatches
- Optional/None handling
- Pydantic validation errors

### Attribute Errors
- Missing attributes
- Wrong object types
- None values not handled
- SDK model mismatches

### Runtime Errors
- None/NoneType errors
- Index out of range
- Key errors
- Division by zero

## Related Commands

- `/analyze-file <file-path>` - Analyze file for issues
- `/find-pattern <pattern-name>` - Find error patterns

## Notes

- Always verify fixes with tests
- Check for similar issues elsewhere
- Document the fix and root cause
- Consider prevention measures

---

**End of Debug Error Command**
