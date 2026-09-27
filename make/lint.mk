# Code quality and linting targets for miri-py

# ===================================
# Quality Assurance Dashboard
# ===================================

.PHONY: qa-dashboard
qa-dashboard: ## 📊 Generate comprehensive quality dashboard with Rich formatting
	@echo "================================================================================"
	@poetry run python scripts/qa/quality_dashboard.py
	@echo "================================================================================"

.PHONY: qa-quick
qa-quick: ## 🔍 Quick quality check (formatting, critical errors, type safety)
	@echo "🔍 Running quick quality checks..."
	@poetry run python scripts/qa/quality_dashboard.py --summary

.PHONY: qa-fix
qa-fix: ## 🔧 Auto-fix formatting and simple linting issues
	@echo "🔧 Auto-fixing code quality issues..."
	@echo "📝 Fixing code formatting..."
	@poetry run black $(SRC_DIR) $(TEST_DIR)
	@echo "📦 Fixing import sorting..."
	@poetry run isort $(SRC_DIR) $(TEST_DIR) --profile black
	@echo "🔧 Fixing simple linting issues..."
	@poetry run ruff check $(SRC_DIR) $(TEST_DIR) --fix --select=F401,F841,I001 || true
	@echo "✅ Auto-fix complete!"

.PHONY: qa-src
qa-src: ## 📊 Quality dashboard for source code only
	@poetry run python scripts/qa/quality_dashboard.py --section src --table

.PHONY: qa-tests
qa-tests: ## 📊 Quality dashboard for test code only
	@poetry run python scripts/qa/quality_dashboard.py --section tests --table

.PHONY: qa-overall
qa-overall: ## 📊 Quality dashboard for overall project metrics
	@poetry run python scripts/qa/quality_dashboard.py --section overall --table

# ===================================
# MIRI Linter Tools
# ===================================

.PHONY: miri-lint-deps
miri-lint-deps: ## 🧪 Run MIRI linter on project dependencies
	@echo "🧪 Running MIRI linter on project dependencies..."
	@poetry run miri lint .venv/lib/python3.13/site-packages --batch --summary-only

.PHONY: miri-lint-deps-full
miri-lint-deps-full: ## 🧪 Run MIRI linter on project dependencies (full report)
	@echo "🧪 Running MIRI linter on project dependencies (full report)..."
	@poetry run miri lint .venv/lib/python3.13/site-packages --batch --top=10

.PHONY: miri-lint-deps-pattern
miri-lint-deps-pattern: ## 🧪 Run MIRI linter on specific dependency pattern (usage: make miri-lint-deps-pattern PATTERN=click*)
	@echo "🧪 Running MIRI linter on dependencies matching pattern: $(PATTERN)"
	@poetry run miri lint .venv/lib/python3.13/site-packages --batch --pattern="$(PATTERN)" --top=3

.PHONY: miri-lint-package
miri-lint-package: ## 🧪 Analyze a specific package (usage: make miri-lint-package PACKAGE=package_name [SCORING_METHOD=method])
	@if [ -z "$(PACKAGE)" ]; then \
		echo "❌ Error: Please specify PACKAGE=package_name"; \
		echo "Example: make miri-lint-package PACKAGE=pydantic"; \
		echo "Optional: make miri-lint-package PACKAGE=pydantic SCORING_METHOD=package_quality_lenient"; \
		exit 1; \
	fi
	@echo "🔍 Analyzing package: $(PACKAGE)"
	@if [ -n "$(SCORING_METHOD)" ]; then \
		poetry run miri lint .venv/lib/python3.13/site-packages/$(PACKAGE) --enhanced --scoring-method $(SCORING_METHOD); \
	else \
		poetry run miri lint .venv/lib/python3.13/site-packages/$(PACKAGE) --enhanced; \
	fi

.PHONY: miri-lint-project
miri-lint-project: ## 🧪 Run MIRI linter on current project
	@echo "🧪 Running MIRI linter on current project..."
	@poetry run miri lint . --detailed

.PHONY: miri-lint-report
miri-lint-report: ## 🧪 Generate comprehensive MIRI linter report for dependencies
	@echo "🧪 Generating comprehensive MIRI linter report..."
	@mkdir -p reports
	@poetry run miri lint .venv/lib/python3.13/site-packages --batch --format=json --output=reports/miri-dependencies-report.json
	@echo "📊 Report saved to reports/miri-dependencies-report.json"
	@poetry run miri lint . --format=json --output=reports/miri-project-report.json
	@echo "📊 Project report saved to reports/miri-project-report.json"

.PHONY: miri-lint-help
miri-lint-help: ## 🧪 Show MIRI linter help and examples
	@echo "🧪 MIRI Linter Usage Examples:"
	@echo ""
	@echo "📦 Dependency Analysis:"
	@echo "  make miri-lint-deps              # Quick summary of all dependencies"
	@echo "  make miri-lint-deps-full         # Full report with top/bottom performers"
	@echo "  make miri-lint-deps-pattern PATTERN=click*  # Analyze specific packages"
	@echo "  make miri-lint-package PACKAGE=pydantic     # Analyze single package"
	@echo ""
	@echo "🏠 Project Analysis:"
	@echo "  make miri-lint-project           # Detailed analysis of current project"
	@echo ""
	@echo "📊 Reports:"
	@echo "  make miri-lint-report            # Generate JSON reports for CI/CD"
	@echo ""
	@echo "🔧 Direct CLI Usage:"
	@echo "  poetry run miri lint --help      # Full CLI help"
	@echo "  poetry run miri lint .venv/lib/python3.13/site-packages --batch"
	@echo "  poetry run miri lint package.whl --detailed"
	@echo ""

.PHONY: ruff-check
ruff-check: ## 🔧 Run Ruff linting with statistics
	@echo "🔧 Running Ruff linting analysis..."
	@poetry run ruff check $(SRC_DIR) $(TEST_DIR) --statistics

.PHONY: ruff-fix
ruff-fix: ## 🔧 Auto-fix Ruff linting issues
	@echo "🔧 Auto-fixing Ruff issues..."
	@poetry run ruff check $(SRC_DIR) $(TEST_DIR) --fix

.PHONY: mypy-check
mypy-check: ## 🎯 Run MyPy type checking
	@echo "🎯 Running MyPy type checking..."
	@poetry run mypy $(SRC_DIR)

.PHONY: black-check
black-check: ## 📝 Check Black code formatting
	@echo "📝 Checking Black code formatting..."
	@poetry run black --check --diff $(SRC_DIR) $(TEST_DIR)

.PHONY: black-fix
black-fix: ## 📝 Auto-fix Black code formatting
	@echo "📝 Auto-fixing Black code formatting..."
	@poetry run black $(SRC_DIR) $(TEST_DIR)

.PHONY: isort-check
isort-check: ## 📦 Check import sorting
	@echo "📦 Checking import sorting..."
	@poetry run isort --check-only --diff $(SRC_DIR) $(TEST_DIR) --profile black

.PHONY: isort-fix
isort-fix: ## 📦 Auto-fix import sorting
	@echo "📦 Auto-fixing import sorting..."
	@poetry run isort $(SRC_DIR) $(TEST_DIR) --profile black

.PHONY: bandit-check
bandit-check: ## 🔒 Run Bandit security analysis
	@echo "🔒 Running Bandit security analysis..."
	@poetry run bandit -r $(SRC_DIR) --severity-level medium

# ===================================
# Legacy Targets (maintained for compatibility)
# ===================================

.PHONY: lint
lint: format-check type-check style-check ## Run all linting checks

.PHONY: lint-fix
lint-fix: format type-check ## Run linting with auto-fixes

.PHONY: format
format: ## Format code with black and isort
	@echo "Formatting code with black..."
	poetry run black $(SRC_DIR) $(TEST_DIR)
	@echo "Sorting imports with isort..."
	poetry run isort $(SRC_DIR) $(TEST_DIR)

.PHONY: format-check
format-check: ## Check code formatting without making changes
	@echo "Checking code formatting..."
	poetry run black --check --diff $(SRC_DIR) $(TEST_DIR)
	poetry run isort --check-only --diff $(SRC_DIR) $(TEST_DIR)

.PHONY: type-check
type-check: ## Run type checking with mypy
	@echo "Running type checks..."
	poetry run mypy $(SRC_DIR)

.PHONY: style-check
style-check: ## Run style checks with flake8
	@echo "Running style checks..."
	poetry run flake8 $(SRC_DIR) $(TEST_DIR)

.PHONY: security-check
security-check: ## Run security checks with bandit
	@echo "Running security checks..."
	bandit -r $(SRC_DIR) -f json -o security-report.json || true
	bandit -r $(SRC_DIR)

.PHONY: complexity-check
complexity-check: ## Check code complexity
	@echo "Checking code complexity..."
	radon cc $(SRC_DIR) --min B
	radon mi $(SRC_DIR) --min B

.PHONY: lint-report
lint-report: ## Generate comprehensive linting report
	@echo "Generating linting report..."
	mkdir -p reports
	$(FLAKE8) $(SRC_DIR) --format=html --htmldir=reports/flake8 || true
	$(MYPY) $(SRC_DIR) --html-report reports/mypy || true
	bandit -r $(SRC_DIR) -f html -o reports/bandit.html || true

.PHONY: pre-commit
pre-commit: ## Run pre-commit hooks on all files
	@echo "Running pre-commit hooks..."
	pre-commit run --all-files

.PHONY: pre-commit-update
pre-commit-update: ## Update pre-commit hooks
	@echo "Updating pre-commit hooks..."
	pre-commit autoupdate

# Quality gates
.PHONY: quality-gate
quality-gate: ## Run quality gate checks (for CI)
	@echo "Running quality gate checks..."
	$(BLACK) --check $(SRC_DIR) $(TEST_DIR)
	$(ISORT) --check-only $(SRC_DIR) $(TEST_DIR)
	$(FLAKE8) $(SRC_DIR) $(TEST_DIR)
	$(MYPY) $(SRC_DIR)

.PHONY: quality-report
quality-report: ## Generate quality metrics report
	@echo "Generating quality report..."
	mkdir -p reports
	echo "# Code Quality Report" > reports/quality.md
	echo "Generated: $$(date)" >> reports/quality.md
	echo "" >> reports/quality.md
	echo "## Code Statistics" >> reports/quality.md
	find $(SRC_DIR) -name "*.py" | xargs wc -l | tail -1 >> reports/quality.md
	echo "" >> reports/quality.md
	echo "## Complexity Metrics" >> reports/quality.md
	radon cc $(SRC_DIR) --total-average >> reports/quality.md || true

# Setup linting tools
.PHONY: setup-lint
setup-lint: ## Set up linting tools and configuration
	@echo "Setting up linting tools..."
	$(PIP) install black isort mypy flake8 bandit radon pre-commit
	pre-commit install

# The released checks package this mirror is vendored from. The digest is
# the one published in that release's SHA256SUMS; the sync refuses a wheel
# that does not match it, so bumping the standard means changing both.
CHECKS_WHEEL_URL ?= https://github.com/miri-whl/miri-standard/releases/download/0.7.2/miri_standard_checks-0.7.2-py3-none-any.whl
CHECKS_WHEEL_SHA256 ?= 7c161a2e6fdee8fc5d6610325f552fb8b71b73cec8c0de56f77e1056e8c1c712

.PHONY: sync-checks
sync-checks: ## 🔄 Sync vendored MIRI Standard check definitions (from the released wheel)
	@echo "Syncing from the released checks wheel. Override with WHEEL=<path|url> SHA256=<digest>."
	poetry run python scripts/sync_checks.py \
		--wheel $(CHECKS_WHEEL_URL) --sha256 $(CHECKS_WHEEL_SHA256)
