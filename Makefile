# Makefile for miri-py
# MIRI Standard Python Implementation Tools

# Variables
PYTHON := python3
PIP := pip
PYTEST := pytest
BLACK := black
MYPY := mypy
FLAKE8 := flake8
ISORT := isort

# Directories
SRC_DIR := src
TEST_DIR := tests
DOCS_DIR := docs
BUILD_DIR := .tmp/build
DIST_DIR := .tmp/dist
TMP_DIR := .tmp

# Test directories
UNIT_TEST_DIR := $(TEST_DIR)/unit
INTEGRATION_TEST_DIR := $(TEST_DIR)/integration

# Include make modules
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
	@echo "MIRI-Py Development Commands"
	@echo "============================"
	@echo ""
	@echo "Installation:"
	@grep -E '^[a-zA-Z_-]+:.*?## .*$$' make/install.mk | sort | awk 'BEGIN {FS = ":.*?## "}; {printf "  \033[36m%-20s\033[0m %s\n", $$1, $$2}'
	@echo ""
	@echo "Testing:"
	@grep -E '^[a-zA-Z_-]+:.*?## .*$$' make/test.mk | sort | awk 'BEGIN {FS = ":.*?## "}; {printf "  \033[36m%-20s\033[0m %s\n", $$1, $$2}'
	@echo ""
	@echo "Code Quality:"
	@grep -E '^[a-zA-Z_-]+:.*?## .*$$' make/lint.mk | sort | awk 'BEGIN {FS = ":.*?## "}; {printf "  \033[36m%-20s\033[0m %s\n", $$1, $$2}'
	@echo ""
	@echo "Build & Release:"
	@grep -E '^[a-zA-Z_-]+:.*?## .*$$' make/build.mk | sort | awk 'BEGIN {FS = ":.*?## "}; {printf "  \033[36m%-20s\033[0m %s\n", $$1, $$2}'
	@echo ""
	@echo "Documentation:"
	@grep -E '^[a-zA-Z_-]+:.*?## .*$$' make/docs.mk | sort | awk 'BEGIN {FS = ":.*?## "}; {printf "  \033[36m%-20s\033[0m %s\n", $$1, $$2}'
	@echo ""
	@echo "Cleanup:"
	@grep -E '^[a-zA-Z_-]+:.*?## .*$$' make/clean.mk | sort | awk 'BEGIN {FS = ":.*?## "}; {printf "  \033[36m%-20s\033[0m %s\n", $$1, $$2}'
	@echo ""
	@echo "Development Workflow:"
	@echo "  1. make install-dev    # Set up development environment"
	@echo "  2. make test-unit      # Run unit tests"
	@echo "  3. make lint           # Check code quality"
	@echo "  4. make test-integration # Run integration tests"
	@echo "  5. make build          # Build package"

# Quick development targets
.PHONY: dev
dev: install-dev lint test-unit ## Set up development environment and run basic checks

.PHONY: ci
ci: lint test-unit test-integration ## Run all CI checks

.PHONY: all
all: clean install-dev lint test-unit test-integration build docs ## Run complete build pipeline
