# Code quality and linting targets for miri-py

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
