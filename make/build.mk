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

# pyproject.toml declines twine on purpose ("dependency conflicts"), so
# every `twine` line here ran a binary that is installed nowhere: this
# target exited 2 and the release targets below would have too. poetry
# does the same jobs natively — `check` for metadata, `publish` for
# upload — so nothing needs installing and `build-deps` has no reason to
# exist. The wheel itself is opened and read, because `poetry check`
# validates pyproject, not the artifact.
.PHONY: build-check
build-check: build ## Build and check package integrity
	@echo "Checking package integrity..."
	@poetry check
	@poetry run python -c "import pathlib, sys, zipfile; \
	  w = sorted(pathlib.Path('$(DIST_DIR)').glob('*.whl')); \
	  sys.exit('no wheel in $(DIST_DIR)') if not w else None; \
	  [zipfile.ZipFile(p).testzip() for p in w]; \
	  print(f'✓ {len(w)} wheel(s) readable:', *(p.name for p in w))"

# Release targets
.PHONY: release-test
release-test: build-check ## Upload to test PyPI
	@echo "Uploading to test PyPI..."
	@poetry publish --repository testpypi --dist-dir $(DIST_DIR)

.PHONY: release
release: build-check ## Upload to PyPI (production)
	@echo "Uploading to PyPI..."
	@poetry publish --dist-dir $(DIST_DIR)

.PHONY: release-check
release-check: ## Check if package can be released
	@echo "Checking release readiness..."
	@poetry check --strict

# Version management
.PHONY: version
version: ## Show current version
	@echo "Current version:"
	@$(PYTHON) -c "import tomllib; print(tomllib.load(open('pyproject.toml', 'rb'))['project']['version'])"

.PHONY: version-bump-patch
version-bump-patch: ## Bump patch version (0.1.0 -> 0.1.1)
	@echo "Bumping patch version..."
	@poetry version patch

.PHONY: version-bump-minor
version-bump-minor: ## Bump minor version (0.1.0 -> 0.2.0)
	@echo "Bumping minor version..."
	@poetry version minor

.PHONY: version-bump-major
version-bump-major: ## Bump major version (0.1.0 -> 1.0.0)
	@echo "Bumping major version..."
	@poetry version major

# Installation verification
.PHONY: install-local
install-local: build ## Install locally built package
	@echo "Installing local build..."
	@poetry run pip install $(DIST_DIR)/*.whl --force-reinstall

.PHONY: test-install
test-install: ## Test installation from test PyPI
	@echo "Testing installation from test PyPI..."
	@poetry run pip install --index-url https://test.pypi.org/simple/ miri-py

.PHONY: verify-install
verify-install: ## Verify package installation and CLI
	@echo "Verifying installation..."
	@poetry run miri --version
	@poetry run miri --help
	@poetry run python -c "import miri_py; print('✓ Package imports successfully')"

# Note: clean-build target is defined in make/clean.mk
