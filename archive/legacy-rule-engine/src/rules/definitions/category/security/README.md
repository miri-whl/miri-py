# Security Validation Rules

This directory contains validation rules focused on detecting security vulnerabilities, unsafe practices, and potential threats in Python packages.

## Overview

Security validation is critical for ensuring that Python packages are safe to use and don't introduce vulnerabilities into applications. These rules detect known security issues, unsafe coding patterns, and potential attack vectors.

## What This Directory Validates

### 1. Vulnerability Detection (`vulnerabilities.json`)
Detects known security vulnerabilities in packages and their dependencies.

**Validation Sources**:
- **PyPA Advisory Database**: Official Python security advisories
- **CVE Database**: Common Vulnerabilities and Exposures
- **GitHub Security Advisories**: Platform-specific security reports
- **OSV Database**: Open Source Vulnerabilities database

**Detection Methods**:
- Package version matching against vulnerability databases
- Dependency tree analysis for transitive vulnerabilities
- SBOM (Software Bill of Materials) generation and analysis
- Integration with `pip-audit`, `safety`, and similar tools

### 2. Hardcoded Secrets (`secrets.json`)
Detects hardcoded credentials, API keys, and other sensitive information.

**Secret Types Detected**:
- API keys and tokens
- Database passwords and connection strings
- Private keys and certificates
- OAuth tokens and refresh tokens
- Cloud service credentials (AWS, Azure, GCP)
- Generic high-entropy strings

**Detection Patterns**:
- Regex patterns for common secret formats
- Entropy analysis for random strings
- Context-aware detection (variable names, comments)
- Integration with `bandit`, `semgrep`, and secret scanners

### 3. File Operations (`file-operations.json`)
Validates file operations for security risks.

**Security Concerns**:
- Path traversal vulnerabilities (../../../etc/passwd)
- Unsafe file permissions (world-writable files)
- Temporary file handling
- Archive extraction (zip bombs, path traversal)
- File upload validation

### 4. Cryptography (`cryptography.json`)
Validates cryptographic implementations and usage.

**Cryptographic Issues**:
- Weak or deprecated algorithms (MD5, SHA1 for security)
- Hardcoded cryptographic keys
- Improper random number generation
- Insecure SSL/TLS configurations
- Certificate validation bypasses

### 5. General Security (`general-security.json`)
Covers various security best practices and common vulnerabilities.

**Security Patterns**:
- SQL injection vulnerabilities
- Command injection risks
- Unsafe deserialization (pickle, eval)
- Cross-site scripting (XSS) in web frameworks
- Input validation bypasses

## Rule Categories by Severity

### Critical (SEC-001 to SEC-099)
**Immediate Security Threats**:
- Known high-severity CVEs
- Hardcoded credentials in public repositories
- Remote code execution vulnerabilities
- Privilege escalation issues

**Examples**:
- `SEC-001`: Known security vulnerability with CVSS score > 7.0
- `SEC-010`: Hardcoded API key detected
- `SEC-020`: Unsafe deserialization pattern

### Error (SEC-100 to SEC-199)
**Significant Security Concerns**:
- Medium-severity vulnerabilities
- Unsafe coding patterns
- Deprecated security functions
- Missing security controls

**Examples**:
- `SEC-101`: Medium-severity vulnerability (CVSS 4.0-6.9)
- `SEC-110`: Weak cryptographic algorithm usage
- `SEC-120`: Unsafe file operation pattern

### Warning (SEC-200 to SEC-299)
**Security Best Practices**:
- Low-severity vulnerabilities
- Security configuration issues
- Missing security headers
- Outdated dependencies with potential risks

**Examples**:
- `SEC-201`: Low-severity vulnerability (CVSS < 4.0)
- `SEC-210`: Missing security configuration
- `SEC-220`: Outdated dependency with known issues

### Info (SEC-300 to SEC-399)
**Security Recommendations**:
- Security enhancement suggestions
- Best practice recommendations
- Security tool integration suggestions
- Documentation improvements

## External Tool Integration

### Primary Security Tools

#### pip-audit
**Purpose**: Official PyPA vulnerability scanner
**Integration**: `SEC-001` to `SEC-050`
**Usage**: Scans dependencies against PyPA Advisory Database
```bash
pip-audit --format=json --output=audit-report.json
```

#### safety
**Purpose**: Dependency vulnerability scanner
**Integration**: `SEC-051` to `SEC-070`
**Usage**: Checks dependencies against Safety DB
```bash
safety check --json --output=safety-report.json
```

#### bandit
**Purpose**: Python code security analyzer
**Integration**: `SEC-100` to `SEC-150`
**Usage**: Static analysis for common security issues
```bash
bandit -f json -o bandit-report.json -r src/
```

#### semgrep
**Purpose**: Static analysis for security patterns
**Integration**: `SEC-151` to `SEC-200`
**Usage**: Advanced pattern matching for security issues
```bash
semgrep --config=auto --json --output=semgrep-report.json src/
```

### Specialized Tools

#### truffleHog
**Purpose**: Secret detection in git repositories
**Integration**: `SEC-010` to `SEC-030`
**Usage**: Finds hardcoded secrets and credentials

#### gitleaks
**Purpose**: Git secret scanner
**Integration**: `SEC-031` to `SEC-040`
**Usage**: Detects secrets in git history

#### vulture
**Purpose**: Dead code finder (security through code reduction)
**Integration**: `SEC-250` to `SEC-260`
**Usage**: Identifies unused code that could hide vulnerabilities

## Common Security Issues and Fixes

### Known Vulnerabilities
**Problem**: Package has known CVE
```bash
# ❌ Vulnerable dependency
requests==2.25.0  # Has CVE-2023-32681
```

**Solution**: Update to patched version
```bash
# ✅ Updated dependency
requests>=2.31.0  # Patched version
```

### Hardcoded Secrets
**Problem**: API keys in source code
```python
# ❌ Hardcoded secret
API_KEY = "sk-1234567890abcdef"
DATABASE_URL = "postgresql://user:password@localhost/db"
```

**Solution**: Use environment variables
```python
# ✅ Environment variables
import os
API_KEY = os.environ.get("API_KEY")
DATABASE_URL = os.environ.get("DATABASE_URL")
```

### Unsafe File Operations
**Problem**: Path traversal vulnerability
```python
# ❌ Unsafe file access
def read_file(filename):
    return open(f"/app/data/{filename}").read()
```

**Solution**: Validate and sanitize paths
```python
# ✅ Safe file access
import os
from pathlib import Path

def read_file(filename):
    # Validate filename
    safe_path = Path("/app/data") / filename
    safe_path = safe_path.resolve()

    # Ensure path is within allowed directory
    if not str(safe_path).startswith("/app/data/"):
        raise ValueError("Invalid file path")

    return safe_path.read_text()
```

### Weak Cryptography
**Problem**: Using deprecated hash functions
```python
# ❌ Weak hashing
import hashlib
password_hash = hashlib.md5(password.encode()).hexdigest()
```

**Solution**: Use strong, modern algorithms
```python
# ✅ Strong hashing
import bcrypt
password_hash = bcrypt.hashpw(password.encode(), bcrypt.gensalt())
```

## Security Configuration

### CI/CD Integration
Add security scanning to your pipeline:
```yaml
name: Security Scan
on: [push, pull_request]

jobs:
  security:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v3

      - name: Install dependencies
        run: pip install pip-audit safety bandit

      - name: Run MIRI security linter
        run: miri lint . --security-only

      - name: Run pip-audit
        run: pip-audit --format=json --output=audit.json

      - name: Run safety check
        run: safety check --json --output=safety.json

      - name: Run bandit
        run: bandit -f json -o bandit.json -r src/
```

### Pre-commit Hooks
```yaml
# .pre-commit-config.yaml
repos:
  - repo: https://github.com/PyCQA/bandit
    rev: 1.7.5
    hooks:
      - id: bandit
        args: ['-c', 'pyproject.toml']

  - repo: local
    hooks:
      - id: miri-security
        name: MIRI Security Lint
        entry: miri lint --security-only
        language: system
        pass_filenames: false
```

## Adding New Security Rules

### 1. Identify Security Concern
- Is it a known vulnerability pattern?
- Does it represent unsafe coding practice?
- Is it detectable through static analysis?
- What's the potential impact?

### 2. Choose Detection Method
- **External Tool**: Use existing security tools when possible
- **Pattern Matching**: For code patterns and string detection
- **Dependency Analysis**: For vulnerability databases
- **Custom Logic**: For complex security validations

### 3. Determine Severity
- **Critical**: Immediate exploitation risk, public exposure
- **Error**: Significant risk, should be fixed before release
- **Warning**: Best practice violation, moderate risk
- **Info**: Recommendation for security improvement

### 4. Rule Template
```json
{
  "code": "SEC-XXX",
  "name": "Security Issue Name",
  "category": "security",
  "severity": "critical|error|warning|info",
  "short_message": "Brief security concern description",
  "long_message": "Detailed explanation of security impact and risk",
  "fix_message": "Specific remediation steps",
  "documentation_url": "Link to security advisory or documentation",
  "validator_class": "miri_py.linter.validators.security.{ValidatorClass}",
  "validator_config": {
    "cve_ids": ["CVE-2023-XXXX"],
    "severity_threshold": "medium",
    "patterns": ["regex patterns for detection"]
  },
  "applies_to": ["wheel", "source", "installed"],
  "tags": ["vulnerability", "cve", "security-category"],
  "dependencies": ["external-security-tool"]
}
```

## Security Resources

### Vulnerability Databases
- **PyPA Advisory Database**: https://github.com/pypa/advisory-database
- **CVE Database**: https://cve.mitre.org/
- **NVD**: https://nvd.nist.gov/
- **OSV**: https://osv.dev/

### Security Guidelines
- **OWASP Top 10**: https://owasp.org/www-project-top-ten/
- **Python Security**: https://python-security.readthedocs.io/
- **PyPA Security**: https://packaging.python.org/guides/analyzing-pypi-package-downloads/

### Tools Documentation
- **pip-audit**: https://pypi.org/project/pip-audit/
- **safety**: https://pypi.org/project/safety/
- **bandit**: https://bandit.readthedocs.io/
- **semgrep**: https://semgrep.dev/docs/

This comprehensive security validation ensures that Python packages are safe, secure, and follow security best practices throughout their lifecycle.
