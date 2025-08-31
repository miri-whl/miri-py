# Cleanup targets for miri-py

.PHONY: clean
clean: clean-build clean-test clean-docs clean-cache clean-tmp ## Clean all artifacts

.PHONY: clean-build
clean-build: ## Clean build artifacts
	@echo "Cleaning build artifacts..."
	rm -rf $(BUILD_DIR)/
	rm -rf $(DIST_DIR)/
	rm -rf *.egg-info/
	find . -name "*.pyc" -delete
	find . -name "__pycache__" -type d -exec rm -rf {} + 2>/dev/null || true

.PHONY: clean-test
clean-test: ## Clean test artifacts
	@echo "Cleaning test artifacts..."
	rm -rf .tmp/htmlcov/
	rm -rf .tmp/coverage/
	rm -rf .tmp/.coverage*
	rm -rf .pytest_cache/
	find $(TEST_DIR) -name "*.pyc" -delete
	find $(TEST_DIR) -name "__pycache__" -type d -exec rm -rf {} + 2>/dev/null || true

.PHONY: clean-docs
clean-docs: ## Clean documentation artifacts
	@echo "Cleaning documentation artifacts..."
	rm -rf $(DOCS_DIR)/_build/
	rm -rf $(DOCS_DIR)/api/

.PHONY: clean-cache
clean-cache: ## Clean Python cache files
	@echo "Cleaning Python cache files..."
	find . -name "*.pyc" -delete
	find . -name "__pycache__" -type d -exec rm -rf {} + 2>/dev/null || true
	find . -name "*.pyo" -delete
	find . -name ".DS_Store" -delete

.PHONY: clean-tmp
clean-tmp: ## Clean temporary directory
	@echo "Cleaning temporary files..."
	rm -rf $(TMP_DIR)/

.PHONY: clean-reports
clean-reports: ## Clean linting and quality reports
	@echo "Cleaning reports..."
	rm -rf .tmp/reports/
	rm -rf .tmp/security-report.json

.PHONY: clean-venv
clean-venv: ## Remove virtual environment (be careful!)
	@echo "WARNING: This will remove the current virtual environment!"
	@read -p "Are you sure? [y/N] " -n 1 -r; \
	echo; \
	if [[ $$REPLY =~ ^[Yy]$$ ]]; then \
		deactivate 2>/dev/null || true; \
		rm -rf venv/ .venv/; \
		echo "Virtual environment removed."; \
	else \
		echo "Cancelled."; \
	fi

.PHONY: clean-all
clean-all: clean clean-reports ## Clean everything including reports

.PHONY: reset
reset: clean-all ## Reset project to clean state (keeps source code)
	@echo "Resetting project to clean state..."
	git clean -fdx --exclude=src/ --exclude=tests/ --exclude=docs/ --exclude=make/ --exclude=Makefile --exclude=pyproject.toml --exclude=README.md --exclude=LICENSE || true
