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
# Scoring this project against the standard
# ===================================
#
# Six targets stood here, all invoking `miri lint`, which was removed in
# 0.7.0 and exits 2. Five of them scored every distribution in
# site-packages in batch; `miri score` takes a single WHEEL_PATH and has
# no equivalent, so they are deleted rather than pointed at something
# that cannot do their job. A target that cannot work is worse than an
# absent one: it reads as supported.
#
# `miri-lint-project` is the one with a real replacement, and the one
# CLAUDE.md names, so it survives as `miri-score-project`.

.PHONY: miri-score-project
miri-score-project: ## 🧪 Build this project's wheel and score it against the standard
	@echo "🧪 Building and scoring miri-py against the MIRI Standard..."
	poetry run miri build --attest --api-graph --output-dir $(TMP_DIR)/score
	poetry run miri score $(TMP_DIR)/score/*.whl

.PHONY: miri-score-project-json
miri-score-project-json: ## 🧪 The same score as JSON, for CI or a diff
	@mkdir -p reports
	poetry run miri build --attest --api-graph --output-dir $(TMP_DIR)/score
	poetry run miri score $(TMP_DIR)/score/*.whl --json > reports/miri-project-report.json
	@echo "📊 Report saved to reports/miri-project-report.json"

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
CHECKS_WHEEL_URL ?= https://github.com/miri-whl/miri-standard/releases/download/0.7.4/miri_standard_checks-0.7.4-py3-none-any.whl
CHECKS_WHEEL_SHA256 ?= 4bc079af4c78f22a37868f787bdfee768a16ecd0e17f2664962277f9a83bfdac

.PHONY: sync-checks
sync-checks: ## 🔄 Sync vendored MIRI Standard check definitions (from the released wheel)
	@echo "Syncing from the released checks wheel. Override with WHEEL=<path|url> SHA256=<digest>."
	poetry run python scripts/sync_checks.py \
		--wheel $(CHECKS_WHEEL_URL) --sha256 $(CHECKS_WHEEL_SHA256)
