# MIRI-py Quick Start Guide

<div align="center">
  <img src="assets/img/miri-green.png" alt="MIRI Standard" width="150"/>
</div>

Welcome to MIRI-py! This guide will get you up and running with the MIRI Standard Python implementation tools in just a few minutes.

## 🚀 Quick Setup (30 seconds)

### Prerequisites
- Python 3.8+
- Poetry (recommended) or pip
- Git

### One-Command Setup
```bash
git clone https://github.com/miri-whl/miri-py.git
cd miri-py
make setup
```

That's it! The setup script will:
- ✅ Check system dependencies
- ✅ Create virtual environment
- ✅ Install all dependencies
- ✅ Set up git hooks
- ✅ Configure development environment

## 📊 Check Everything is Working

```bash
# Run the beautiful quality dashboard
make qa-dashboard

# Run tests to verify installation
make test-unit
```

## 🏅 Score a Wheel Against the MIRI Standard

The `score` command runs the standard's 40 committee-defined checks
(`MIRI-PY-001…040`) and reports the two scores — Conformance (additive
weights, MUST-gated, Gold/Silver/Bronze) and Health (severity-graded
violations under a versioned profile):

```bash
miri score dist/pkg-1.0.0-py3-none-any.whl            # Rich console output
miri score pkg.whl --format json -o report.json       # lint-report-v1 document
miri score pkg.whl --format pdf                        # branded PDF report
miri score pkg.whl --execute --network                 # enable sandbox + live checks
miri score pkg.whl --previous-release prior.whl        # silent-removal detection
```

Checks needing capabilities the run lacks are skipped with the standard's
reasons — forfeited and reported, never silently passed. Exit code 1 on
non-conformance makes it a drop-in CI gate. PDF rendering uses any installed
Chrome/Chromium/Edge (no extra dependencies).

## 🛠️ Development Workflow

### Daily Development Commands

```bash
# Check code quality (beautiful Rich-formatted dashboard)
make qa-dashboard

# Auto-fix formatting and simple issues
make qa-fix

# Run tests
make test-unit              # Fast unit tests
make test-integration       # Full integration tests

# Individual quality checks
make ruff-check            # Linting
make mypy-check            # Type checking
make black-check           # Code formatting
make bandit-check          # Security analysis
```

### Before Committing

```bash
# Quick quality check
make qa-quick

# Auto-fix any issues
make qa-fix

# Run all tests
make test-unit test-integration
```

Pre-commit hooks will automatically run when you commit, ensuring code quality.

## 🎯 Using MIRI-py CLI

Once installed, you can use the `miri` command:

```bash
# Activate virtual environment
poetry shell

# Check MIRI compliance of a project
miri check

# Validate against MIRI Standard
miri validate

# Generate agent metadata
miri generate

# Initialize MIRI in existing project
miri init

# Get help
miri --help
```

## 📁 Project Structure

```
miri-py/
├── src/miri_py/           # Main package code
│   ├── cli/              # Command-line interface
│   ├── core/             # Core validation and generation logic
│   ├── parsers/          # Code analysis and parsing
│   └── builders/         # Metadata generation
├── tests/                # Test suite
│   ├── unit/            # Fast unit tests
│   └── integration/     # End-to-end tests
├── scripts/              # Development scripts
│   ├── qa/              # Quality assurance tools
│   └── setup/           # Environment setup
├── make/                 # Organized Makefile targets
└── .tmp/                # Build artifacts (gitignored)
```

## 🔧 Advanced Setup Options

### Force Complete Re-setup
```bash
make setup-force
```

### Setup Individual Components
```bash
make setup-deps           # Install/update dependencies only
make setup-hooks          # Install git hooks only
make setup-check          # Verify environment is working
```

### Environment Information
```bash
make setup-info           # Show environment details
make setup-help           # Detailed setup help
```

## 🧪 Testing

### Running Tests
```bash
# All tests with coverage
make test-coverage

# Specific test types
make test-unit            # Unit tests only
make test-integration     # Integration tests only
make test-cli             # CLI-specific tests

# Watch mode (continuous testing)
make test-watch
```

### Test Coverage
Coverage reports are generated in `.tmp/htmlcov/` and can be viewed in your browser.

## 📊 Quality Assurance

### QA Dashboard
The QA dashboard provides a beautiful, comprehensive view of code quality:

```bash
make qa-dashboard         # Full dashboard
make qa-quick            # Quick summary
make qa-src              # Source code only
make qa-tests            # Test code only
```

### Individual Quality Tools
```bash
make ruff-check          # Linting analysis
make ruff-fix            # Auto-fix linting issues
make mypy-check          # Type checking
make black-check         # Formatting check
make black-fix           # Auto-format code
make isort-check         # Import sorting check
make isort-fix           # Auto-sort imports
make bandit-check        # Security analysis
```

## 🏗️ Building and Distribution

```bash
# Build package
make build               # Build wheel and source distribution
make build-wheel         # Build wheel only
make build-check         # Build and verify integrity

# Clean build artifacts
make clean-build         # Clean build files
make clean-tmp           # Clean temporary files
```

## 🆘 Troubleshooting

### Common Issues

**Poetry not found:**
```bash
# Install Poetry
curl -sSL https://install.python-poetry.org | python3 -
# Or with Homebrew
brew install poetry
```

**Python version issues:**
```bash
# Check Python version
python3 --version
# Should be 3.8 or higher
```

**Virtual environment issues:**
```bash
# Clean and recreate environment
make setup-clean
make setup
```

**Permission errors:**
```bash
# Make scripts executable
chmod +x scripts/setup/setup_dev_environment.sh
chmod +x scripts/qa/quality_dashboard.py
```

### Getting Help

```bash
make help                # Main help
make setup-help          # Setup help
make qa-help             # Quality assurance help (if available)
```

### Environment Check
```bash
make setup-check         # Verify environment is working
make setup-info          # Show environment details
```

## 🎨 Rich Formatting

MIRI-py uses Rich for beautiful terminal output. All quality reports, progress indicators, and help messages are formatted with colors, tables, and panels for an excellent developer experience.

## 🔄 Continuous Integration

The project includes comprehensive CI/CD setup:

- **Pre-commit hooks**: Automatic code quality checks
- **GitHub Actions**: Automated testing and quality gates
- **Quality dashboard**: Beautiful reporting for code health

## 📚 Next Steps

1. **Explore the CLI**: Try `miri --help` to see all available commands
2. **Run Quality Dashboard**: `make qa-dashboard` for a comprehensive code quality overview
3. **Read the Documentation**: Check out the full documentation in `docs/`
4. **Contribute**: See `CONTRIBUTING.md` for contribution guidelines

## 🤝 Getting Help

- **Issues**: [GitHub Issues](https://github.com/miri-whl/miri-py/issues)
- **Discussions**: [GitHub Discussions](https://github.com/miri-whl/miri-py/discussions)
- **MIRI Standard**: [MIRI Standard Documentation](https://github.com/miri-whl/miri-standard)

---

**Happy coding with MIRI-py!** 🎉

The MIRI Standard makes Python packages more agent-friendly, and MIRI-py makes it effortless to adopt the standard in your projects.
