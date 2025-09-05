# Agent Code Quality Testing Framework
# Prefix: agent- for all agent testing commands

.PHONY: agent-help agent-setup agent-clean agent-clean-all agent-cycle
.PHONY: agent-run agent-compare agent-batch agent-test-cursor
.PHONY: agent-copy-whls agent-create-miri-whls agent-list-results

# Default target
agent-help:
	@echo "🤖 Agent Code Quality Testing Framework"
	@echo ""
	@echo "Setup Commands:"
	@echo "  agent-setup           Setup framework and copy WHL files"
	@echo "  agent-copy-whls       Copy WHL files from Phase 2.5"
	@echo "  agent-create-miri-whls Create MIRI-enhanced WHL files"
	@echo ""
	@echo "Testing Commands:"
	@echo "  agent-run             Run single test (MODEL=model PROMPT=prompt PACKAGE=package)"
	@echo "  agent-compare         Compare standard vs MIRI (MODEL=model PROMPT=prompt PACKAGE=package)"
	@echo "  agent-batch           Run all prompts for one model/package"
	@echo "  agent-test-cursor     Test Cursor integration"
	@echo ""
	@echo "Management Commands:"
	@echo "  agent-clean           Clean generated results"
	@echo "  agent-clean-all       Clean everything including logs"
	@echo "  agent-cycle           Clean and run basic test"
	@echo "  agent-list-results    List all generated results"
	@echo ""
	@echo "Examples:"
	@echo "  make agent-run MODEL=claude-3.5-sonnet PROMPT=prompt-1-basic-client PACKAGE=weather-api"
	@echo "  make agent-compare MODEL=gpt-4 PROMPT=prompt-2-comprehensive PACKAGE=saas-app"
	@echo "  make agent-batch MODEL=claude-3.5-sonnet PACKAGE=weather-api"

# Setup and initialization
agent-setup: agent-copy-whls
	@echo "🔧 Setting up agent testing framework..."
	python -m pip install anthropic openai google-generativeai --quiet
	mkdir -p results/standard-whl-results results/miri-whl-results
	@echo "✅ Framework setup complete!"

agent-copy-whls:
	@echo "📦 Copying WHL files from Phase 2.5..."
	cp validation-frameworks/real-world-validation/services/weather-api/dist/*.whl test-packages/standard-whls/ 2>/dev/null || echo "⚠️  Weather API WHL not found - run Phase 2.5 build first"
	cp validation-frameworks/real-world-validation/services/saas-app/dist/*.whl test-packages/standard-whls/ 2>/dev/null || echo "⚠️  SAAS App WHL not found - run Phase 2.5 build first"
	@echo "✅ WHL files copied!"

agent-create-miri-whls:
	@echo "🔮 Creating MIRI-enhanced WHL files..."
	python cli/create_miri_whls.py
	@echo "✅ MIRI-enhanced WHLs created!"

# Testing commands
agent-run:
	@echo "🤖 Running single agent test..."
	@echo "Model: $(MODEL), Prompt: $(PROMPT), Package: $(PACKAGE)"
	python cli/agent_tester.py run \
		--model "$(MODEL)" \
		--prompt "$(PROMPT)" \
		--package "$(PACKAGE)" \
		--type standard

agent-compare:
	@echo "⚖️  Running comparison test (Standard vs MIRI)..."
	@echo "Model: $(MODEL), Prompt: $(PROMPT), Package: $(PACKAGE)"
	python cli/agent_tester.py compare \
		--model "$(MODEL)" \
		--prompt "$(PROMPT)" \
		--package "$(PACKAGE)"

agent-batch:
	@echo "🔄 Running batch tests for all prompts..."
	@echo "Model: $(MODEL), Package: $(PACKAGE)"
	python cli/agent_tester.py batch \
		--model "$(MODEL)" \
		--package "$(PACKAGE)"

agent-test-cursor:
	@echo "🎯 Testing Cursor integration..."
	python cli/test_cursor_integration.py

agent-report:
	@echo "📊 Generating Agent Comparison Report..."
	poetry run python cli/comparison_report.py

# Quick iteration
agent-cycle: agent-clean
	@echo "🔄 Starting fresh iteration cycle..."
	make agent-run MODEL=claude-3.5-sonnet PROMPT=prompt-1-basic-client PACKAGE=weather-api

# Cleanup commands
agent-clean:
	@echo "🧹 Cleaning generated results..."
	rm -rf results/
	mkdir -p results/standard-whl-results results/miri-whl-results
	@echo "✅ Results cleaned!"

agent-clean-logs:
	@echo "🧹 Cleaning logs and debug files..."
	rm -f *.log
	rm -f debug-*.json
	rm -f api-usage-*.txt
	rm -f temp-*.py
	rm -f test-*.py
	rm -f scratch-*.py

agent-clean-all: agent-clean agent-clean-logs
	@echo "✨ All generated content cleaned!"

# Results management
agent-list-results:
	@echo "📊 Generated Results:"
	@echo ""
	@find results/ -name "*.py" -o -name "*.json" | sort

# Development helpers
agent-check-whls:
	@echo "📦 Available WHL files:"
	@echo "Standard WHLs:"
	@ls -la test-packages/standard-whls/ 2>/dev/null || echo "  No standard WHLs found"
	@echo "MIRI-enhanced WHLs:"
	@ls -la test-packages/miri-enhanced-whls/ 2>/dev/null || echo "  No MIRI WHLs found"

agent-config:
	@echo "⚙️  Configuration:"
	@echo "Models: $(shell python -c 'import yaml; print(list(yaml.safe_load(open("config/models.yaml"))["models"].keys()))' 2>/dev/null || echo 'Config not readable')"
	@echo "Prompts: $(shell python -c 'import yaml; print(list(yaml.safe_load(open("config/prompts.yaml"))["prompts"].keys()))' 2>/dev/null || echo 'Config not readable')"
