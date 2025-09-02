# Rule Severities Enumeration

This document defines the severity levels used for validation rule violations in the MIRI linter system.

## Overview

Severity levels indicate the importance and urgency of fixing rule violations. They help users prioritize fixes and understand the impact of different issues.

## Severity Values

| Value | Constant | Priority | Description | Action Required |
|-------|----------|----------|-------------|-----------------|
| `critical` | `SEVERITY_CRITICAL` | 🔴 Highest | Blocking issues that prevent functionality | Must fix immediately |
| `error` | `SEVERITY_ERROR` | 🟠 High | Standards violations and compliance failures | Should fix before release |
| `warning` | `SEVERITY_WARNING` | 🟡 Medium | Best practices and recommendations | Recommended to fix |
| `info` | `SEVERITY_INFO` | 🔵 Low | Informational suggestions for improvement | Optional improvements |

## Detailed Descriptions

### `critical` - Must Fix Immediately
**Priority**: Blocking
**Impact**: Prevents core functionality
**Timeline**: Fix before any release

Critical issues that make packages unusable or dangerous:
- Security vulnerabilities with active exploits
- Package corruption that prevents installation
- Import failures that break basic functionality
- License violations that create legal liability

**Examples**:
- Corrupted wheel file that cannot be installed
- Known security vulnerability with CVE
- Missing required metadata that breaks pip install
- License incompatibility that violates terms

**Scoring Impact**: -50 points per critical violation

### `error` - Should Fix Before Release
**Priority**: High
**Impact**: Standards compliance violations
**Timeline**: Fix before production release

Standards violations and compliance failures:
- PEP specification violations
- Required metadata or files missing
- Format compliance failures
- API contract violations

**Examples**:
- Missing required metadata fields (name, version)
- Invalid wheel filename format (PEP 427)
- Missing LICENSE file
- Invalid dependency specification format

**Scoring Impact**: -15 points per error violation

### `warning` - Recommended to Fix
**Priority**: Medium
**Impact**: Best practices and quality concerns
**Timeline**: Fix in next maintenance cycle

Best practices violations and quality concerns:
- Missing recommended files or metadata
- Suboptimal configuration choices
- Quality indicators below thresholds
- Minor compliance issues

**Examples**:
- Missing CHANGELOG file
- Poor README documentation quality
- Overly restrictive version constraints
- Missing type hints in public API

**Scoring Impact**: -3 points per warning violation

### `info` - Optional Improvements
**Priority**: Low
**Impact**: Suggestions for enhancement
**Timeline**: Consider for future improvements

Informational suggestions that could improve quality:
- Additional documentation opportunities
- Performance optimization suggestions
- Enhanced feature recommendations
- Community best practices

**Examples**:
- Could benefit from additional usage examples
- Consider adding performance benchmarks
- Opportunity to improve test coverage
- Could enhance API documentation

**Scoring Impact**: -1 point per info violation

## Severity Assignment Guidelines

### When to Use `critical`
- Package cannot be installed or imported
- Active security vulnerabilities (CVE with exploit)
- Data corruption or loss potential
- Legal compliance violations
- Complete functionality breakdown

### When to Use `error`
- PEP standard violations
- Required metadata missing
- Format specification violations
- Breaking API changes without deprecation
- License file missing

### When to Use `warning`
- Best practice violations
- Recommended files missing (CHANGELOG, CONTRIBUTING)
- Quality thresholds not met
- Suboptimal but functional configuration
- Minor standard deviations

### When to Use `info`
- Enhancement suggestions
- Performance improvement opportunities
- Additional documentation possibilities
- Community best practices
- Non-essential quality improvements

## Severity in Different Contexts

### Package Type Considerations

| Package Type | Critical Focus | Error Focus | Warning Focus |
|--------------|----------------|-------------|---------------|
| `wheel` | ZIP corruption, install failures | PEP 427 violations, metadata | File quality, documentation |
| `source` | Build system failures | pyproject.toml errors | Best practices |
| `installed` | Import failures, runtime errors | MIRI compliance | API documentation |

### Validation Profile Considerations

#### Production Release Profile
- **Critical**: Block release
- **Error**: Must fix before shipping
- **Warning**: Create tickets for next cycle
- **Info**: Log for future consideration

#### Development Profile
- **Critical**: Immediate fix required
- **Error**: Fix before merge to main
- **Warning**: Address in current sprint
- **Info**: Nice-to-have improvements

#### CI/CD Integration
```yaml
# Example CI configuration
quality_gates:
  critical: 0    # No critical issues allowed
  error: 0       # No error issues allowed
  warning: 5     # Max 5 warnings allowed
  info: 20       # Max 20 info issues allowed
```

## Usage Examples

### Filtering by Severity
```python
from miri_py.linter.rules.constants import (
    SEVERITY_CRITICAL,
    SEVERITY_ERROR,
    SEVERITY_WARNING
)

# Get blocking issues only
blocking_rules = rule_registry.filter_rules(
    severities=[SEVERITY_CRITICAL, SEVERITY_ERROR],
    enabled_only=True
)

# Get all issues except info
important_rules = rule_registry.filter_rules(
    severities=[SEVERITY_CRITICAL, SEVERITY_ERROR, SEVERITY_WARNING],
    enabled_only=True
)
```

### Severity-Based Processing
```python
def process_violations(violations):
    critical_count = sum(1 for v in violations if v.severity == SEVERITY_CRITICAL)
    error_count = sum(1 for v in violations if v.severity == SEVERITY_ERROR)

    if critical_count > 0:
        raise ValidationError("Critical issues must be resolved")

    if error_count > 5:
        print("Warning: High number of errors detected")
```

### Report Formatting
```python
severity_colors = {
    SEVERITY_CRITICAL: "red",
    SEVERITY_ERROR: "orange",
    SEVERITY_WARNING: "yellow",
    SEVERITY_INFO: "blue"
}

severity_icons = {
    SEVERITY_CRITICAL: "🔴",
    SEVERITY_ERROR: "🟠",
    SEVERITY_WARNING: "🟡",
    SEVERITY_INFO: "🔵"
}
```

## Severity Escalation

### When to Escalate Severity
1. **Multiple warnings in same area** → Error
2. **Repeated errors** → Critical
3. **Security implications discovered** → Critical
4. **Breaking changes detected** → Critical

### When to De-escalate Severity
1. **Workarounds available** → Lower by one level
2. **Non-blocking functionality** → Lower by one level
3. **Development/testing only** → Lower by one level

## Examples by Category

### Metadata Issues
```json
{
  "code": "PEP566-001",
  "severity": "error",
  "message": "Missing required field 'name'"
},
{
  "code": "PEP566-002",
  "severity": "warning",
  "message": "Missing recommended field 'author'"
},
{
  "code": "PEP566-003",
  "severity": "info",
  "message": "Could benefit from longer description"
}
```

### File Issues
```json
{
  "code": "FILE-001",
  "severity": "error",
  "message": "Missing LICENSE file"
},
{
  "code": "FILE-002",
  "severity": "warning",
  "message": "Missing CHANGELOG file"
},
{
  "code": "FILE-003",
  "severity": "info",
  "message": "Consider adding CONTRIBUTING guide"
}
```

### Security Issues
```json
{
  "code": "SEC-001",
  "severity": "critical",
  "message": "Known vulnerability CVE-2023-12345"
},
{
  "code": "SEC-002",
  "severity": "error",
  "message": "Hardcoded API key detected"
},
{
  "code": "SEC-003",
  "severity": "warning",
  "message": "Unsafe use of eval() function"
}
```

## Constants Usage

Always use severity constants for type safety:

```python
from miri_py.linter.rules.constants import (
    SEVERITY_CRITICAL,
    SEVERITY_ERROR,
    SEVERITY_WARNING,
    SEVERITY_INFO
)

# Good: Type-safe and IDE-friendly
if violation.severity == SEVERITY_CRITICAL:
    block_release()

# Bad: Fragile magic strings
if violation.severity == "critical":
    block_release()
```
