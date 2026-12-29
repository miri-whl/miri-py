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
	@poetry run ruff format $(LINT_PATHS)
	@echo "🔧 Fixing simple linting issues..."
	@poetry run ruff check $(LINT_PATHS) --fix --select=F401,F841,I001 || true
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

# The wheel is NAMED, not globbed. `miri score` takes one WHEEL_PATH and
# exits 2 on a second argument, so `$(TMP_DIR)/score/*.whl` works only
# while that directory holds exactly one wheel. It broke on the 0.8.3
# release, where the 0.8.2 wheel from the previous release was still
# sitting there. CI never saw it because CI starts with an empty
# `.tmp/`, which is the same clean-run blind spot that let the verify
# gate ship unable to fail. `docs/guides/make-a-wheel-agent-ready.md`
# tells readers not to do this; it was worth taking our own advice.
SCORE_WHEEL = $(TMP_DIR)/score/miri_py-$(shell poetry version -s)-py3-none-any.whl

.PHONY: miri-score-project
miri-score-project: ## 🧪 Build this project's wheel and score it against the standard
	@echo "🧪 Building and scoring miri-py against the MIRI Standard..."
	poetry run miri build --attest --output-dir $(TMP_DIR)/score
	poetry run miri score $(SCORE_WHEEL)

.PHONY: miri-score-project-json
miri-score-project-json: ## 🧪 The same score as JSON, for CI or a diff
	@mkdir -p $(REPORTS_DIR)
	poetry run miri build --attest --output-dir $(TMP_DIR)/score
	poetry run miri score $(SCORE_WHEEL) --json > $(REPORTS_DIR)/miri-project-report.json
	@echo "📊 Report saved to $(REPORTS_DIR)/miri-project-report.json"

# The newest published release of miri-py. The house-rules wheel is
# released from this repository too, so its tags are left out.
# EXCLUDE_TAG is the tag being released, whose release may already exist
# when a failed release job runs again. The score exits 1 on a failed
# MUST, which an accepted removal is, so its exit code is ignored: the
# audit fails on a report that is missing or holds no comparison.
COMPARE_DIR = $(TMP_DIR)/compare
COMPARE_CHECK = MIRI-PY-030
EXCLUDE_TAG ?= none
# Set to 1 to write the accepted list again, after the owner has seen the names.
ACCEPT ?=

.PHONY: compare-release
compare-release: ## 🧪 Fail if a public name went since the last release and nobody accepted it
	@rm -rf $(COMPARE_DIR) && mkdir -p $(COMPARE_DIR)
	@tag=$$(gh release list --limit 100 --exclude-drafts --exclude-pre-releases \
		--json tagName --jq '.[].tagName' \
		| grep -E '^v[0-9]' | grep -vxF '$(EXCLUDE_TAG)' | sort -V | tail -1); \
	echo "🧪 Comparing with $$tag..."; \
	gh release download "$$tag" --pattern 'miri_py-*.whl' --dir $(COMPARE_DIR)/previous
	poetry run miri build --output-dir $(COMPARE_DIR)/new
	-@poetry run miri score $(COMPARE_DIR)/new/*.whl \
		--previous-release $(COMPARE_DIR)/previous/*.whl --json > $(COMPARE_DIR)/report.json
	poetry run python scripts/removed_names_audit.py $(COMPARE_DIR)/report.json \
		--previous $(COMPARE_DIR)/previous/*.whl --check $(COMPARE_CHECK) $(if $(ACCEPT),--accept)

# changelog.json is the source of the changelog the wheel ships: RELEASES in
# words, and the names that differ between the wheels compare-release leaves.
CHANGELOG_CHECK = MIRI-PY-043

.PHONY: changelog
changelog: ## 📝 Write changelog.json from RELEASES and compare-release's two wheels
	poetry run python -m scripts.write_changelog $(COMPARE_DIR)/new/*.whl \
		--previous $(COMPARE_DIR)/previous/*.whl --check $(CHANGELOG_CHECK)

.PHONY: ruff-check
ruff-check: ## 🔧 Run Ruff linting with statistics
	@echo "🔧 Running Ruff linting analysis..."
	@poetry run ruff check $(LINT_PATHS) --statistics

.PHONY: ruff-fix
ruff-fix: ## 🔧 Auto-fix Ruff linting issues
	@echo "🔧 Auto-fixing Ruff issues..."
	@poetry run ruff check $(LINT_PATHS) --fix

.PHONY: mypy-check
mypy-check: ## 🎯 Run MyPy type checking
	@echo "🎯 Running MyPy type checking..."
	@poetry run mypy $(ALL_SRC)

# `black` and `isort` are not declared in pyproject.toml and are not
# installed, so black-check, black-fix, isort-check, isort-fix, qa-fix
# and format all exited 2 on `Command not found`. ruff does both jobs,
# it is what .pre-commit-config.yaml runs (`ruff-format`) and what CI
# checks (`ruff format --check`), and scripts/qa/quality_dashboard.py
# had already been moved across — these targets were the copies nobody
# updated. The old names are kept as aliases because CLAUDE.md and
# habit reach for them.
.PHONY: format-check
format-check: ## 📝 Check formatting (ruff)
	@echo "📝 Checking formatting..."
	@poetry run ruff format --check --diff $(LINT_PATHS)

.PHONY: format-fix
format-fix: ## 📝 Auto-fix formatting (ruff)
	@echo "📝 Auto-fixing formatting..."
	@poetry run ruff format $(LINT_PATHS)

.PHONY: imports-fix
imports-fix: ## 📦 Auto-fix import sorting (ruff I rules)
	@echo "📦 Sorting imports..."
	@poetry run ruff check $(LINT_PATHS) --select=I --fix

.PHONY: black-check black-fix isort-check isort-fix
black-check: format-check
black-fix: format-fix
isort-check: ## 📦 Check import sorting (ruff I rules)
	@poetry run ruff check $(LINT_PATHS) --select=I
isort-fix: imports-fix

.PHONY: bandit-check
bandit-check: ## 🔒 Run Bandit security analysis
	@echo "🔒 Running Bandit security analysis..."
	@poetry run bandit -r $(ALL_SRC) --severity-level medium

# ===================================
# Legacy Targets (maintained for compatibility)
# ===================================

.PHONY: lint
lint: format-check type-check style-check ## Run all linting checks

.PHONY: lint-fix
lint-fix: format type-check ## Run linting with auto-fixes

.PHONY: format
format: format-fix imports-fix ## Format code and sort imports (ruff)

.PHONY: type-check
type-check: ## Run type checking with mypy
	@echo "Running type checks..."
	poetry run mypy $(ALL_SRC)

.PHONY: style-check
style-check: ## Run style checks (ruff)
	@echo "Running style checks..."
	@poetry run ruff check $(LINT_PATHS)

# Same severity floor as bandit-check. Without one this reported 15 Low
# findings and exited 2: B404/B603 on every `subprocess.run([...])` and
# B101 on asserts. Wrapping external tools in subprocess is what
# integrations/ exists to do, and a list argv with no shell=True is the
# form bandit itself recommends — so an unfiltered run fails on the
# architecture, not on a defect.
.PHONY: security-check
security-check: ## Run security checks with bandit
	@echo "Running security checks..."
	@mkdir -p $(TMP_DIR)
	@poetry run bandit -r $(ALL_SRC) --severity-level medium \
	  -f json -o $(TMP_DIR)/security-report.json || true
	@poetry run bandit -r $(ALL_SRC) --severity-level medium

.PHONY: complexity-check
complexity-check: ## Check code complexity
	@echo "Checking code complexity..."
	@poetry run radon cc $(ALL_SRC) --min B
	@poetry run radon mi $(ALL_SRC) --min B

# Every line here is `|| true`, because a linter finding issues must not
# fail report generation. That makes a wrong flag invisible, which is how
# the flake8 `--htmldir` and mypy `--html-report` lines survived after
# flake8 stopped being installed and lxml was never added: the target
# exited 0 and wrote nothing. The test asserts the files appear.
.PHONY: lint-report
lint-report: ## Generate comprehensive linting report
	@echo "Generating linting report..."
	@mkdir -p $(REPORTS_DIR)
	@poetry run ruff check $(ALL_SRC) --output-format=json > $(REPORTS_DIR)/ruff.json || true
	@poetry run mypy $(ALL_SRC) > $(REPORTS_DIR)/mypy.txt || true
	@poetry run bandit -r $(ALL_SRC) -f json -o $(REPORTS_DIR)/bandit.json || true
	@echo "📊 Reports written to $(REPORTS_DIR)/"

.PHONY: pre-commit
pre-commit: ## Run pre-commit hooks on all files
	@echo "Running pre-commit hooks..."
	@poetry run pre-commit run --all-files

.PHONY: pre-commit-update
pre-commit-update: ## Update pre-commit hooks
	@echo "Updating pre-commit hooks..."
	@poetry run pre-commit autoupdate

# Quality gates
.PHONY: quality-gate
quality-gate: ## Run quality gate checks (for CI)
	@echo "Running quality gate checks..."
	@poetry run ruff format --check $(LINT_PATHS)
	@poetry run ruff check $(LINT_PATHS)
	@poetry run mypy $(ALL_SRC)

.PHONY: quality-report
quality-report: ## Generate quality metrics report
	@echo "Generating quality report..."
	@mkdir -p $(REPORTS_DIR)
	@echo "# Code Quality Report" > $(REPORTS_DIR)/quality.md
	@echo "Generated: $$(date)" >> $(REPORTS_DIR)/quality.md
	@echo "" >> $(REPORTS_DIR)/quality.md
	@echo "## Code Statistics" >> $(REPORTS_DIR)/quality.md
	@find $(SRC_DIR) -name "*.py" | xargs wc -l | tail -1 >> $(REPORTS_DIR)/quality.md
	@echo "" >> $(REPORTS_DIR)/quality.md
	@echo "## Complexity Metrics" >> $(REPORTS_DIR)/quality.md
	@poetry run radon cc $(ALL_SRC) --total-average >> $(REPORTS_DIR)/quality.md || true
	@echo "📊 Report written to $(REPORTS_DIR)/quality.md"

# Setup linting tools
.PHONY: setup-lint
setup-lint: ## Install the pre-commit hooks
	@echo "Installing pre-commit hooks..."
	# Installed black, isort, flake8 and radon outside poetry — none of
	# them declared in pyproject.toml, and ruff replaced the first three.
	# The linting tools come from the dev group; this only wires the hooks.
	poetry install --with dev
	poetry run pre-commit install

# The released checks package this mirror is vendored from. The digest is
# the one published in that release's SHA256SUMS; the sync refuses a wheel
# that does not match it, so bumping the standard means changing both.
CHECKS_WHEEL_URL ?= https://github.com/miri-whl/miri-standard/releases/download/0.12.0/miri_standard_checks-0.12.0-py3-none-any.whl
CHECKS_WHEEL_SHA256 ?= 3a1625b0e12cdbe97d797141f77c9fe90fdbd2808b9d47adde8e298fe2e4ed89

.PHONY: sync-checks
sync-checks: ## 🔄 Sync vendored MIRI Standard check definitions (from the released wheel)
	@echo "Syncing from the released checks wheel. Override with WHEEL=<path|url> SHA256=<digest>."
	poetry run python scripts/sync_checks.py \
		--wheel $(CHECKS_WHEEL_URL) --sha256 $(CHECKS_WHEEL_SHA256)

.PHONY: plugin
plugin: ## 🔌 Write the plugin's server list, version and description from the code
	poetry run python scripts/write_plugin.py
