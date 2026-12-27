# Setup targets for miri-py development environment

.PHONY: setup
setup: ## Setup development environment (fresh checkout)
	@echo "🚀 Setting up MIRI-py development environment..."
	@./scripts/setup/setup_dev_environment.sh

.PHONY: setup-force
setup-force: ## Force complete setup even if already configured
	@echo "🔄 Forcing complete development environment setup..."
	@./scripts/setup/setup_dev_environment.sh --force

.PHONY: setup-check
setup-check: ## Check if development environment is properly configured
	@echo "🔍 Checking development environment..."
	@echo "📋 Checking Poetry..."
	@poetry --version || (echo "❌ Poetry not found" && exit 1)
	@echo "📋 Checking virtual environment..."
	@test -d .venv || (echo "❌ Virtual environment not found" && exit 1)
	@echo "📋 Checking dependencies..."
	@poetry run python -c "import miri_py" || (echo "❌ MIRI-py not installed" && exit 1)
	@echo "📋 Checking CLI..."
	@poetry run miri --version || (echo "❌ MIRI CLI not working" && exit 1)
	@echo "✅ Development environment is properly configured!"

.PHONY: setup-clean
setup-clean: ## Clean development environment (removes .venv)
	@echo "🧹 Cleaning development environment..."
	@echo "⚠️  This will remove the virtual environment!"
	@read -p "Are you sure? [y/N] " -n 1 -r; \
	echo; \
	if [[ $$REPLY =~ ^[Yy]$$ ]]; then \
		rm -rf .venv; \
		echo "✅ Virtual environment removed"; \
	else \
		echo "❌ Cancelled"; \
	fi

.PHONY: setup-deps
setup-deps: ## Install/update dependencies only
	@echo "📦 Installing/updating dependencies..."
	@poetry install
	@echo "✅ Dependencies updated"

.PHONY: setup-hooks
setup-hooks: ## Install/update git hooks only
	@echo "🔧 Installing git hooks..."
	@poetry run pre-commit install
	@echo "✅ Git hooks installed"

.PHONY: setup-update-hooks
setup-update-hooks: ## Update pre-commit hooks to latest versions
	@echo "🔄 Updating pre-commit hooks..."
	@poetry run pre-commit autoupdate
	@echo "✅ Pre-commit hooks updated"

.PHONY: setup-test-hooks
setup-test-hooks: ## Test pre-commit hooks on all files
	@echo "🧪 Testing pre-commit hooks..."
	@poetry run pre-commit run --all-files

.PHONY: setup-info
setup-info: ## Show development environment information
	@echo "📊 MIRI-py Development Environment Information"
	@echo ""
	@echo "🏷️  Project Details:"
	@echo "   PROJECT_NAME: miri-py"
	@echo "   PYTHON_VERSION: $(shell python3 --version 2>/dev/null || echo 'Not found')"
	@echo "   POETRY_VERSION: $(shell poetry --version 2>/dev/null || echo 'Not found')"
	@echo "   SRC_DIR: $(SRC_DIR)"
	@echo "   TEST_DIR: $(TEST_DIR)"
	@echo "   TMP_DIR: $(TMP_DIR)"
	@echo ""
	@echo "🐍 Virtual Environment:"
	@if [ -d .venv ]; then \
		echo "   STATUS: ✅ Active"; \
		echo "   PYTHON: $$(poetry run python --version 2>/dev/null || echo 'Error')"; \
		echo "   LOCATION: $$(pwd)/.venv"; \
	else \
		echo "   STATUS: ❌ Not found"; \
	fi
	@echo ""
	@echo "🔧 Git Hooks:"
	@if [ -f .git/hooks/pre-commit ]; then \
		echo "   STATUS: ✅ Installed"; \
	else \
		echo "   STATUS: ❌ Not installed"; \
	fi
	@echo ""
	@echo "📦 Dependencies:"
	@poetry show --tree 2>/dev/null | head -10 || echo "   ERROR: Cannot list dependencies"

.PHONY: setup-help
setup-help: ## Show help for setup targets
	@echo "🚀 MIRI-py Development Setup"
	@echo "============================"
	@echo ""
	@echo "📌 Usage: make <target>"
	@echo ""
	@echo "📋 Available setup targets:"
	@echo ""
	@echo "🔧 Environment Setup:"
	@grep -E '^(setup|setup-force|setup-check):.*?## .*$$' $(CURDIR)/make/setup.mk | awk 'BEGIN {FS = ":.*?## "}; {printf "  %-25s %s\n", $$1, $$2}'
	@echo ""
	@echo "🧹 Cleanup:"
	@grep -E '^setup-clean:.*?## .*$$' $(CURDIR)/make/setup.mk | awk 'BEGIN {FS = ":.*?## "}; {printf "  %-25s %s\n", $$1, $$2}'
	@echo ""
	@echo "📦 Dependencies & Hooks:"
	@grep -E '^(setup-deps|setup-hooks|setup-update-hooks|setup-test-hooks):.*?## .*$$' $(CURDIR)/make/setup.mk | awk 'BEGIN {FS = ":.*?## "}; {printf "  %-25s %s\n", $$1, $$2}'
	@echo ""
	@echo "ℹ️  Information:"
	@grep -E '^(setup-info|setup-help):.*?## .*$$' $(CURDIR)/make/setup.mk | awk 'BEGIN {FS = ":.*?## "}; {printf "  %-25s %s\n", $$1, $$2}'
	@echo ""
	@echo "💡 Quick Start:"
	@echo "  make setup              # Complete development environment setup"
	@echo "  make setup-check        # Verify environment is working"
	@echo "  make qa-dashboard       # Check code quality"
	@echo ""

.PHONY: serena-setup
serena-setup: ## Set up Serena for this checkout, prove it finds callers, and turn its Claude Code hooks on
	@poetry run python scripts/setup/serena.py setup

.PHONY: serena-check
serena-check: ## Check that Serena finds callers in this checkout (changes nothing)
	@poetry run python scripts/setup/serena.py check
