# Find Pattern Command

## Purpose
Find all instances of a specific code pattern or anti-pattern across the codebase.

## When to Use
Use this command to:
- Find all instances of a pattern before refactoring
- Check for consistency issues
- Identify anti-patterns
- Audit codebase for specific patterns
- Find code that needs updating

## Common Patterns

### Magic Numbers/Strings
**Pattern:** Hard-coded numeric or string values
**Use Case:** Replace with constants, improve maintainability

### Error Handling Patterns
**Pattern:** Exception handling, error responses
**Use Case:** Standardize error handling, find missing error handling

### Type Safety Issues
**Pattern:** Missing type hints, `Any` types, type violations
**Use Case:** Improve type safety, MyPy compliance

### Pydantic Violations
**Pattern:** Pydantic model anti-patterns
**Use Case:** Enforce Pydantic best practices

### Testing Patterns
**Pattern:** Test structure, mocking patterns
**Use Case:** Standardize testing approach

### Documentation Gaps
**Pattern:** Missing docstrings, TODO comments
**Use Case:** Improve documentation

## Process

### Step 1: Identify Pattern
Specify the pattern to find:
- Pattern name (e.g., "magic numbers")
- Pattern description
- Example of the pattern

### Step 2: Search Codebase
Search for pattern instances:
- Use grep/ripgrep for text patterns
- Use AST parsing for code patterns
- Use semantic search for conceptual patterns

### Step 3: Analyze Results
For each match:
- **Location:** File and line number
- **Context:** Surrounding code
- **Severity:** Critical/Important/Consider
- **Impact:** What needs to be changed

### Step 4: Generate Report
Provide structured report:

```markdown
# Pattern Search: Magic Numbers

## Summary
- **Total Instances:** 47
- **Files Affected:** 12
- **Severity:** Medium

## Critical Instances (Must Fix)
1. **src/miri_py/linter/validators/standard_whl.py:243**
   ```python
   if count > 100:  # Magic number
   ```
   **Recommendation:** Use constant `MAX_VIOLATION_COUNT = 100`

2. **src/miri_py/core/generator.py:156**
   ```python
   timeout = 30  # Magic number
   ```
   **Recommendation:** Use constant `DEFAULT_TIMEOUT = 30`

## Important Instances (Should Fix)
[Additional instances...]

## Consider Instances (Nice to Have)
[Additional instances...]

## Recommendations
1. Create constants file for common values
2. Replace magic numbers with named constants
3. Add comments explaining why specific values are used
```

## Pattern Examples

### Example 1: Find Magic Numbers
```
User: /find-pattern magic-numbers
Assistant: [Searches for hard-coded numbers, provides report]
```

### Example 2: Find Missing Type Hints
```
User: /find-pattern missing-type-hints
Assistant: [Finds functions without type hints, provides report]
```

### Example 3: Find Pydantic Violations
```
User: /find-pattern pydantic-violations
Assistant: [Finds Pydantic anti-patterns, provides report]
```

## Built-in Patterns

### Common Patterns Available:
- `magic-numbers` - Hard-coded numeric values
- `magic-strings` - Hard-coded string values
- `missing-type-hints` - Functions without type hints
- `any-types` - Use of `Any` type
- `missing-docstrings` - Functions/classes without docstrings
- `todo-comments` - TODO/FIXME comments
- `error-handling-gaps` - Missing error handling
- `pydantic-violations` - Pydantic anti-patterns
- `hasattr-usage` - Use of hasattr (Pydantic violation)
- `optional-none` - Optional types with None defaults

## Custom Patterns

You can also search for custom patterns:
- Regex patterns
- Code structure patterns
- Import patterns
- Function signature patterns

## Output Format

The report should include:
1. **Summary** - Total instances, files affected, severity
2. **Critical Instances** - Must fix (with code examples)
3. **Important Instances** - Should fix
4. **Consider Instances** - Nice to have
5. **Recommendations** - How to fix the pattern

## Related Commands

- `/analyze-file <file-path>` - Analyze specific file

## Notes

- Search is read-only (non-destructive)
- Focus on actionable results
- Prioritize by severity
- Provide code examples for each instance

---

**End of Find Pattern Command**
