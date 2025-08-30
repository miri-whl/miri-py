# Build and release targets for miri-py

.PHONY: build
build: clean-build ## Build source and wheel distributions
	@echo "Building package..."
	mkdir -p $(DIST_DIR)
	poetry build --output $(DIST_DIR)

.PHONY: build-wheel
build-wheel: clean-build ## Build wheel distribution only
	@echo "Building wheel..."
	mkdir -p $(DIST_DIR)
	poetry build --format wheel --output $(DIST_DIR)

.PHONY: build-sdist
build-sdist: clean-build ## Build source distribution only
	@echo "Building source distribution..."
	mkdir -p $(DIST_DIR)
	poetry build --format sdist --output $(DIST_DIR)

.PHONY: build-check
build-check: build ## Build and check package integrity
	@echo "Checking package integrity..."
	poetry run twine check $(DIST_DIR)/*

.PHONY: build-deps
build-deps: ## Install build dependencies
	@echo "Installing build dependencies..."
	poetry add --group dev twine

# Release targets
.PHONY: release-test
release-test: build-check ## Upload to test PyPI
	@echo "Uploading to test PyPI..."
	twine upload --repository testpypi $(DIST_DIR)/*

.PHONY: release
release: build-check ## Upload to PyPI (production)
	@echo "Uploading to PyPI..."
	twine upload $(DIST_DIR)/*

.PHONY: release-check
release-check: ## Check if package can be released
	@echo "Checking release readiness..."
	$(PYTHON) -m build --check
	twine check $(DIST_DIR)/* || echo "Run 'make build' first"

# Version management
.PHONY: version
version: ## Show current version
	@echo "Current version:"
	@$(PYTHON) -c "import tomllib; print(tomllib.load(open('pyproject.toml', 'rb'))['project']['version'])"

.PHONY: version-bump-patch
version-bump-patch: ## Bump patch version (0.1.0 -> 0.1.1)
	@echo "Bumping patch version..."
	bump2version patch

.PHONY: version-bump-minor
version-bump-minor: ## Bump minor version (0.1.0 -> 0.2.0)
	@echo "Bumping minor version..."
	bump2version minor

.PHONY: version-bump-major
version-bump-major: ## Bump major version (0.1.0 -> 1.0.0)
	@echo "Bumping major version..."
	bump2version major

# Installation verification
.PHONY: install-local
install-local: build ## Install locally built package
	@echo "Installing local build..."
	$(PIP) install $(DIST_DIR)/*.whl --force-reinstall

.PHONY: test-install
test-install: ## Test installation from test PyPI
	@echo "Testing installation from test PyPI..."
	$(PIP) install --index-url https://test.pypi.org/simple/ miri-py

.PHONY: verify-install
verify-install: ## Verify package installation and CLI
	@echo "Verifying installation..."
	miri --version
	miri --help
	$(PYTHON) -c "import miri_py; print('✓ Package imports successfully')"

# Clean build artifacts
.PHONY: clean-build
clean-build: ## Clean build artifacts
	@echo "Cleaning build artifacts..."
	rm -rf $(BUILD_DIR)/
	rm -rf $(DIST_DIR)/
	rm -rf *.egg-info/
	find . -name "*.pyc" -delete
	find . -name "__pycache__" -type d -exec rm -rf {} + 2>/dev/null || true
