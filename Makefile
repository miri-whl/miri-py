# Makefile for miri-py
# MIRI Standard Python Implementation Tools

# Variables.
#
# Every tool the makefiles invoke must be declared in pyproject.toml's dev
# group and run through `poetry run`. BLACK, MYPY, FLAKE8 and ISORT stood
# here as bare names: black, isort and flake8 are not declared and are not
# installed, so `quality-gate` and `lint-report` ran `black`/`flake8` from
# PATH, found nothing, and either exited 2 or wrote an empty report. ruff
# does all three jobs and is what pre-commit and CI already run.
# tests/unit/test_make_targets.py enforces the rule.
PYTHON := python3
PYTEST := pytest
# make/docs.mk calls $(POETRY), which was never defined, so every one
# of its seven recipes expanded to a bare `run ...` and exited 2. CI
# builds the docs by invoking mkdocs directly, so nothing caught it.
POETRY := poetry

# Directories
SRC_DIR := src
TEST_DIR := tests
# Both source roots. The lint and type targets took `SRC_DIR` alone,
# which stopped covering the tree when the framework was split out.
ALL_SRC := src miri-framework/src
# What the lint targets cover: both source roots and both test roots.
LINT_PATHS := src miri-framework/src tests miri-framework/tests
# The framework ships its own suite, and CI runs `pytest tests
# miri-framework/tests`. `make test` covered only `tests/`, so a change
# that broke the framework suite passed locally and failed in CI — which
# is exactly what happened to the pdf_report signature changes. A local
# gate that is narrower than the remote one is not a gate.
FRAMEWORK_TEST_DIR := miri-framework/tests
DOCS_DIR := docs
BUILD_DIR := .tmp/build
DIST_DIR := .tmp/dist
TMP_DIR := .tmp
# Reports are build artifacts, so they belong under .tmp/ like every
# other one. They were written to a repo-root reports/ that .gitignore
# did not cover and `make clean` — which already removes .tmp/reports/
# — never touched, so they showed up as untracked files.
REPORTS_DIR := $(TMP_DIR)/reports

# Test directories
UNIT_TEST_DIR := $(TEST_DIR)/unit
INTEGRATION_TEST_DIR := $(TEST_DIR)/integration

# Include make modules
include make/setup.mk
include make/install.mk
include make/test.mk
include make/lint.mk
include make/build.mk
include make/docs.mk
include make/clean.mk

# Default target
.DEFAULT_GOAL := help

# Help target
.PHONY: help
help: ## Show this help message
	@echo "🚀 MIRI-py Development Commands"
	@echo "==============================="
	@echo ""
	@echo "🔧 Environment Setup:"
	@grep -E '^[a-zA-Z_-]+:.*?## .*$$' make/setup.mk | head -6 | awk 'BEGIN {FS = ":.*?## "}; {printf "  \033[36m%-20s\033[0m %s\n", $$1, $$2}'
	@echo ""
	@echo "📊 Quality Assurance:"
	@grep -E '^qa-[a-zA-Z_-]+:.*?## .*$$' make/lint.mk | head -6 | awk 'BEGIN {FS = ":.*?## "}; {printf "  \033[36m%-20s\033[0m %s\n", $$1, $$2}'
	@echo ""
	@echo "🧪 MIRI Linter:"
	@grep -E '^miri-lint-[a-zA-Z_-]+:.*?## .*$$' make/lint.mk | head -4 | awk 'BEGIN {FS = ":.*?## "}; {printf "  \033[36m%-20s\033[0m %s\n", $$1, $$2}'
	@echo ""
	@echo "🧪 Testing:"
	@grep -E '^test-[a-zA-Z_-]+:.*?## .*$$' make/test.mk | head -5 | awk 'BEGIN {FS = ":.*?## "}; {printf "  \033[36m%-20s\033[0m %s\n", $$1, $$2}'
	@echo ""
	@echo "🔍 Code Quality Tools:"
	@grep -E '^(ruff-check|mypy-check|black-check|bandit-check):.*?## .*$$' make/lint.mk | awk 'BEGIN {FS = ":.*?## "}; {printf "  \033[36m%-20s\033[0m %s\n", $$1, $$2}'
	@echo ""
	@echo "📦 Build & Release:"
	@grep -E '^build[a-zA-Z_-]*:.*?## .*$$' make/build.mk | head -4 | awk 'BEGIN {FS = ":.*?## "}; {printf "  \033[36m%-20s\033[0m %s\n", $$1, $$2}'
	@echo ""
	@echo "🧹 Cleanup:"
	@grep -E '^clean[a-zA-Z_-]*:.*?## .*$$' make/clean.mk | head -3 | awk 'BEGIN {FS = ":.*?## "}; {printf "  \033[36m%-20s\033[0m %s\n", $$1, $$2}'
	@echo ""
	@echo "💡 Quick Start Workflow:"
	@echo "  1. make setup          # Complete development environment setup"
	@echo "  2. make qa-dashboard   # Check code quality with beautiful dashboard"
	@echo "  3. make test-unit      # Run unit tests"
	@echo "  4. make qa-fix         # Auto-fix any formatting issues"
	@echo "  5. make test-integration # Run integration tests"
	@echo ""
	@echo "📚 More Help:"
	@echo "  make setup-help        # Detailed setup commands"
	@echo "  make qa-help           # Quality assurance help (if available)"

# Quick development targets
.PHONY: dev
dev: install-dev lint test-unit ## Set up development environment and run basic checks

.PHONY: ci
ci: lint test-unit test-integration ## Run all CI checks

.PHONY: all
all: clean install-dev lint test-unit test-integration build docs ## Run complete build pipeline
