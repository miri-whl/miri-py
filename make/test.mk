# Testing targets for miri-py

.PHONY: fixtures
fixtures: ## Build and install the consumption fixture wheels (consumer-family rules need them)
	poetry run python scripts/build_fixture_wheels.py --install

.PHONY: test
test: test-unit test-integration ## Run all tests

# CI's test job, as CI runs it: the fixture wheels, then every test in
# both suites, slow ones included, with the coverage floor. The tests run
# on every core (`-n auto`) and in a new order each run (pytest-randomly),
# which took the job from about 12 minutes to about 3. The run ends with
# the order's seed; `--randomly-seed=N` replays it. `make test` is
# narrower: it skips slow tests, which has let a red CI through. The
# version is the other gap: CI runs Python $(CI_PYTHON), and PR #75 failed
# there on a signature only 3.11 reports, so the target says when this
# one differs.
# tests/unit/test_ci_parity.py fails when CI's command or version moves
# away from these two.
CI_PYTHON := 3.11
CI_PYTEST_ARGS := tests miri-framework/tests -n auto --cov=src/miri_py --cov-fail-under=65 --cov-report=term --tb=short -q

.PHONY: test-ci
test-ci: fixtures ## Run the test job exactly as CI does: every test incl. slow, parallel, random order, coverage floor
	@version=$$(poetry run python -c 'import sys; print("%d.%d" % sys.version_info[:2])'); \
	if [ "$$version" != "$(CI_PYTHON)" ]; then \
		echo "note: CI runs Python $(CI_PYTHON) and this is $$version; a failure only $(CI_PYTHON) shows can still pass here"; \
	fi
	poetry run pytest $(CI_PYTEST_ARGS)

.PHONY: test-unit
# The fast gate: unit tests without the slow ones, on every core. Tests
# build and write into their own temporary folders, not the checkout, so
# workers never race over one folder: a full parallel run leaves the tree
# as it found it.
test-unit: ## Run unit tests (fast: excludes slow-marked tests; parallel; no coverage)
	@echo "Running unit tests (fast, parallel)..."
	poetry run pytest $(UNIT_TEST_DIR) $(FRAMEWORK_TEST_DIR) -m "not slow" -n auto --tb=short -p no:cacheprovider

.PHONY: test-unit-all
test-unit-all: ## Run ALL unit tests incl. slow, with coverage (~4 min)
	@echo "Running all unit tests with coverage..."
	mkdir -p .tmp/htmlcov
	poetry run pytest $(UNIT_TEST_DIR) $(FRAMEWORK_TEST_DIR) --tb=short --cov=src/miri_py --cov-report=term --cov-report=html:.tmp/htmlcov/unit

# The real-wheel corpus: eight wheels from PyPI, 11 KB to 16 MB, pinned
# by URL and SHA-256. They are fetched rather than committed because
# botocore alone is 16 MB, and the corpus test skips with a hint when
# they are absent, so this target is what makes it run. Nothing in it is
# executed: third-party archives are read as archives, never with
# --execute.
.PHONY: fetch-real-wheels
fetch-real-wheels: ## Fetch the pinned real-wheel corpus into .tmp/real-wheels
	poetry run python scripts/fetch_real_wheels.py

.PHONY: test-real-wheels
test-real-wheels: fetch-real-wheels ## Score the real-wheel corpus
	poetry run pytest tests/integration/test_real_wheel_corpus.py -v

.PHONY: test-integration
test-integration: ## Run integration tests only
	@echo "Running integration tests..."
	mkdir -p .tmp/htmlcov
	poetry run pytest $(INTEGRATION_TEST_DIR) --tb=short --cov=src/miri_py --cov-report=term --cov-report=html:.tmp/htmlcov/integration

.PHONY: test-cli
test-cli: ## Run CLI-specific tests
	@echo "Running CLI tests..."
	poetry run pytest $(TEST_DIR) -v -m cli --tb=short

.PHONY: test-fast
test-fast: ## Run fast tests only (exclude slow tests)
	@echo "Running fast tests..."
	poetry run pytest $(TEST_DIR) -v -m "not slow" --tb=short

.PHONY: test-compact
test-compact: ## Run tests with compact output and coverage summary
	@echo "Running tests with compact output..."
	poetry run pytest $(TEST_DIR) -q --cov=src/miri_py --cov-report=term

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

# Note: clean-test target is defined in make/clean.mk

# The audits CI gates on, with CI's ceilings — verbatim.
#
# These were being run locally as bare invocations without their ceiling
# arguments, which is not the same check: `untyped_audit.py` prints a
# count and exits 0, while `--ceiling 7` is what fails the build. Two
# audits were being run that CI does not gate on, and `untyped_audit`
# was not being run at all, so "guards clean" locally meant something
# weaker than green CI. If this list and the workflow ever disagree,
# the workflow is right and this is the bug.
#
# `house-rules check` holds the ast-grep rules at the ceilings recorded in
# house-rules.toml, so its line carries no number. CI runs it with
# `--format github`, and on a pull request with `--base`, which changes
# what it marks but not whether it passes.
.PHONY: audits
audits: ## Run the CI audit gates with CI's ceilings
	poetry run house-rules check
	poetry run python scripts/untyped_audit.py --ceiling 10
	poetry run basedpyright
	poetry run python scripts/isinstance_audit.py --ceiling 215
	poetry run python scripts/bare_generic_audit.py --ceiling 34
	poetry run python scripts/index_literal_audit.py --ceiling 32
	poetry run python scripts/dead_constant_audit.py --ceiling
	poetry run python scripts/declarative_audit.py --floor 49
	poetry run python scripts/file_size_audit.py --cap 700
	poetry run python scripts/check_id_audit.py --ceiling-src 0 --ceiling-tests 268
	poetry run python scripts/import_direction_audit.py
	poetry run python scripts/conformance_map_audit.py
	@echo "audits: all CI gates pass"
