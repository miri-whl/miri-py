# Documentation targets for miri-py

.PHONY: docs
docs: docs-build ## Build documentation

.PHONY: docs-build
docs-build: ## Build Sphinx documentation
	@echo "Building documentation..."
	cd $(DOCS_DIR) && make html

.PHONY: docs-clean
docs-clean: ## Clean documentation build artifacts
	@echo "Cleaning documentation..."
	cd $(DOCS_DIR) && make clean

.PHONY: docs-serve
docs-serve: docs-build ## Serve documentation locally
	@echo "Serving documentation at http://localhost:8000"
	cd $(DOCS_DIR)/_build/html && $(PYTHON) -m http.server 8000

.PHONY: docs-watch
docs-watch: ## Build and watch documentation for changes
	@echo "Watching documentation for changes..."
	sphinx-autobuild $(DOCS_DIR) $(DOCS_DIR)/_build/html --host 0.0.0.0 --port 8000

.PHONY: docs-linkcheck
docs-linkcheck: ## Check documentation for broken links
	@echo "Checking documentation links..."
	cd $(DOCS_DIR) && make linkcheck

.PHONY: docs-spelling
docs-spelling: ## Check documentation spelling
	@echo "Checking documentation spelling..."
	cd $(DOCS_DIR) && make spelling

# API documentation
.PHONY: docs-api
docs-api: ## Generate API documentation from docstrings
	@echo "Generating API documentation..."
	sphinx-apidoc -o $(DOCS_DIR)/api $(SRC_DIR) --force --module-first

.PHONY: docs-cli
docs-cli: ## Generate CLI documentation
	@echo "Generating CLI documentation..."
	sphinx-click --module miri_py.cli.main --command cli > $(DOCS_DIR)/cli.rst

# Documentation setup
.PHONY: docs-setup
docs-setup: ## Set up documentation environment
	@echo "Setting up documentation..."
	mkdir -p $(DOCS_DIR)
	$(PIP) install sphinx sphinx-rtd-theme myst-parser sphinx-click sphinx-autobuild
	cd $(DOCS_DIR) && sphinx-quickstart --quiet --project "miri-py" --author "MIRI Standard Team" --release "0.1.0" --language en --makefile --batchfile

.PHONY: docs-requirements
docs-requirements: ## Install documentation dependencies
	@echo "Installing documentation dependencies..."
	$(PIP) install -e ".[docs]"
