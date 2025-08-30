# Testing targets for miri-py

.PHONY: test
test: test-unit test-integration ## Run all tests

.PHONY: test-unit
test-unit: ## Run unit tests only
	@echo "Running unit tests..."
	mkdir -p .tmp/htmlcov
	poetry run pytest $(UNIT_TEST_DIR) -v --tb=short --cov=src/miri_py --cov-report=term-missing --cov-report=html:.tmp/htmlcov/unit

.PHONY: test-integration
test-integration: ## Run integration tests only
	@echo "Running integration tests..."
	mkdir -p .tmp/htmlcov
	poetry run pytest $(INTEGRATION_TEST_DIR) -v --tb=short --cov=src/miri_py --cov-report=term-missing --cov-report=html:.tmp/htmlcov/integration

.PHONY: test-cli
test-cli: ## Run CLI-specific tests
	@echo "Running CLI tests..."
	poetry run pytest $(TEST_DIR) -v -m cli --tb=short

.PHONY: test-fast
test-fast: ## Run fast tests only (exclude slow tests)
	@echo "Running fast tests..."
	poetry run pytest $(TEST_DIR) -v -m "not slow" --tb=short

.PHONY: test-slow
test-slow: ## Run slow tests only
	@echo "Running slow tests..."
	poetry run pytest $(TEST_DIR) -v -m slow --tb=short

.PHONY: test-coverage
test-coverage: ## Run tests with detailed coverage report
	@echo "Running tests with coverage..."
	mkdir -p .tmp/htmlcov .tmp/coverage
	poetry run pytest $(TEST_DIR) --cov=src/miri_py --cov-report=html:.tmp/htmlcov --cov-report=xml:.tmp/coverage/coverage.xml --cov-report=term-missing --cov-fail-under=80

.PHONY: test-watch
test-watch: ## Run tests in watch mode (requires pytest-watch)
	@echo "Running tests in watch mode..."
	poetry run ptw -- $(TEST_DIR) -v --tb=short

.PHONY: test-debug
test-debug: ## Run tests with debugging enabled
	@echo "Running tests with debugging..."
	poetry run pytest $(TEST_DIR) -v -s --tb=long --pdb

.PHONY: test-parallel
test-parallel: ## Run tests in parallel (requires pytest-xdist)
	@echo "Running tests in parallel..."
	poetry run pytest $(TEST_DIR) -v -n auto --tb=short

.PHONY: test-benchmark
test-benchmark: ## Run performance benchmarks (requires pytest-benchmark)
	@echo "Running benchmarks..."
	poetry run pytest $(TEST_DIR) -v --benchmark-only --benchmark-sort=mean

.PHONY: test-examples
test-examples: ## Test example code and templates
	@echo "Testing example code..."
	poetry run pytest tests/test_examples.py -v

.PHONY: test-schemas
test-schemas: ## Test JSON schema validation
	@echo "Testing JSON schemas..."
	poetry run pytest tests/test_schemas.py -v

# Test setup targets
.PHONY: setup-test-env
setup-test-env: ## Set up test environment
	@echo "Setting up test environment..."
	mkdir -p $(UNIT_TEST_DIR)
	mkdir -p $(INTEGRATION_TEST_DIR)
	mkdir -p $(TEST_DIR)/fixtures
	mkdir -p $(TEST_DIR)/data
	touch $(UNIT_TEST_DIR)/__init__.py
	touch $(INTEGRATION_TEST_DIR)/__init__.py

.PHONY: clean-test
clean-test: ## Clean test artifacts
	@echo "Cleaning test artifacts..."
	rm -rf .tmp/htmlcov/
	rm -rf .tmp/coverage/
	rm -rf .tmp/.coverage*
	rm -rf .pytest_cache/
	find $(TEST_DIR) -name "*.pyc" -delete
	find $(TEST_DIR) -name "__pycache__" -type d -exec rm -rf {} + 2>/dev/null || true
