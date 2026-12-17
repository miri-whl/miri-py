# Installation targets for miri-py (Poetry)

.PHONY: install
install: ## Install package and dependencies with Poetry
	poetry install

.PHONY: install-dev
install-dev: ## Install package with all development dependencies
	poetry install --with dev,docs --extras mcp
	poetry run pre-commit install

.PHONY: install-prod
install-prod: ## Install package for production (no dev dependencies)
	poetry install --only main

.PHONY: install-docs
install-docs: ## Install package with documentation dependencies
	poetry install --with docs

.PHONY: install-server
install-server: ## Install package with the MCP server extra (miri serve)
	poetry install --extras mcp

.PHONY: setup-venv
setup-venv: ## Set up virtual environment with Poetry
	poetry config virtualenvs.in-project true
	poetry install --with dev,docs --extras mcp

.PHONY: update-deps
update-deps: ## Update all dependencies to latest versions
	poetry update

.PHONY: show-deps
show-deps: ## Show dependency tree
	poetry show --tree

.PHONY: check-deps
check-deps: ## Check for dependency conflicts and security issues
	poetry check
	poetry show --outdated

.PHONY: export-deps
export-deps: ## Export dependencies to requirements.txt format
	poetry export -f requirements.txt --output requirements.txt --with dev,docs --extras mcp
