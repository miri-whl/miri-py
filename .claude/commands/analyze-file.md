# Analyze File Command

## Purpose
Comprehensive analysis of a specific file or module.

## When to Use
Use this command to:
- Understand complex code before modifying
- Prepare for refactoring
- Review code quality
- Identify potential issues
- Check compliance with standards
- Understand dependencies and relationships

## Process

### Step 1: Read and Parse File
- Read the target file completely
- Parse code structure (classes, functions, imports)
- Identify language and framework patterns

### Step 2: Analyze Code Structure
Analyze:
- **File organization:**
  - Imports and dependencies
  - Class/function hierarchy
  - Module structure
  - Code organization patterns

- **Complexity metrics:**
  - Cyclomatic complexity
  - Function/class sizes
  - Nesting depth
  - Code duplication

### Step 3: Check Standards Compliance
Verify against `.cursor/rules/`:
- ✅ **Pydantic patterns** - Model definitions, validation
- ✅ **Type safety** - Type hints, MyPy compliance
- ✅ **Error handling** - Exception handling patterns
- ✅ **Dependency management** - Poetry usage, no direct pip
- ✅ **Testing** - Test coverage, test patterns
- ✅ **Documentation** - Docstrings, comments
- ✅ **Memory bank patterns** - Documentation standards

### Step 4: Identify Potential Issues
Check for:
- **Bugs:**
  - Logic errors
  - Edge cases not handled
  - Race conditions
  - Resource leaks

- **Performance:**
  - Inefficient algorithms
  - Unnecessary computations
  - Memory usage issues
  - Database query optimization

- **Security:**
  - Input validation
  - Authentication/authorization
  - Sensitive data handling
  - SQL injection risks

- **Maintainability:**
  - Code clarity
  - Magic numbers/strings
  - Hard-coded values
  - Tight coupling

### Step 5: Check Test Coverage
- Find related test files
- Analyze test coverage
- Identify missing test cases
- Assess test quality

### Step 6: Find Related Files
Identify:
- **Callers:** Files that import/use this file
- **Callees:** Files imported/used by this file
- **Related:** Similar patterns, related functionality
- **Dependencies:** External dependencies

### Step 7: Generate Analysis Report
Provide structured report:

```markdown
# File Analysis: src/miri_py/linter/validators/miri_compliance.py

## Overview
- **Lines of Code:** 395
- **Classes:** 1 (MIRIComplianceValidator)
- **Functions:** 8
- **Complexity:** Medium

## Structure
- ✅ Well-organized service class
- ✅ Clear separation of concerns
- ⚠️ Some methods are long (>50 lines)

## Standards Compliance
- ✅ Pydantic models used correctly
- ✅ Type hints present
- ✅ Error handling implemented
- ⚠️ Missing docstrings on 2 methods
- ⚠️ One magic number found (line 243)

## Potential Issues
- **Bug Risk:** Medium
  - Missing null check in `update()` method (line 245)
- **Performance:** Good
  - No obvious performance issues
- **Security:** Good
  - Input validation present

## Test Coverage
- ✅ Unit tests: 12 tests, 95% coverage
- ⚠️ Missing: Edge case for concurrent updates

## Dependencies
- **Imports:** 15 dependencies
- **Key Dependencies:**
  - miri_py.linter.integrations
  - miri_py.linter.models.results
  - miri_py.constants

## Related Files
- **Callers:** 5 files use MIRIComplianceValidator
- **Callees:** 8 files imported
- **Similar:** QualityAssessmentValidator (similar pattern)

## Recommendations
1. Add docstrings to `_transform_data()` and `_validate_input()`
2. Replace magic number with constant
3. Add null check in `update()` method
4. Add test for concurrent update scenario
```

## Examples

### Example 1: Analyze Service File
```
User: /analyze-file src/miri_py/linter/validators/miri_compliance.py
Assistant: [Provides comprehensive analysis]
```

### Example 2: Analyze Before Refactoring
```
User: /analyze-file src/miri_py/core/generator.py
Assistant: [Shows structure, dependencies, suggests refactoring approach]
```

## Output Format

The analysis should include:
1. **Executive Summary** - Quick overview
2. **Structure Analysis** - Code organization
3. **Standards Compliance** - Rule violations
4. **Issue Identification** - Bugs, performance, security
5. **Test Coverage** - Coverage status and gaps
6. **Dependencies** - Import analysis
7. **Related Files** - Callers, callees, similar code
8. **Recommendations** - Actionable improvements

## Related Commands

- `/find-pattern <pattern-name>` - Find patterns across codebase

## Notes

- Analysis is non-destructive (read-only)
- Focus on actionable insights
- Prioritize issues by severity
- Provide code examples for recommendations

---

**End of Analyze File Command**
