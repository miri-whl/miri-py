# Task Management SAAS Makefile
# Development and build automation for the Task Management SAAS service

.PHONY: install dev-install test lint format type-check build clean run docs help

# Default target
help:
	@echo "Task Management SAAS - Available targets:"
	@echo "  install      Install package dependencies"
	@echo "  dev-install  Install package in development mode with dev dependencies"
	@echo "  test         Run test suite"
	@echo "  lint         Run code linting (black, isort)"
	@echo "  format       Format code (black, isort)"
	@echo "  type-check   Run type checking (mypy)"
	@echo "  build        Build wheel package"
	@echo "  clean        Clean build artifacts"
	@echo "  run          Run the API server"
	@echo "  docs         Open API documentation"
	@echo "  demo         Run demo workflow"
	@echo "  help         Show this help message"

# Installation
install:
	pip install .

dev-install:
	pip install -e ".[dev]"

# Testing and Quality
test:
	pytest -v --cov=saas_app --cov-report=term-missing

lint:
	black --check src/ tests/
	isort --check-only src/ tests/

format:
	black src/ tests/
	isort src/ tests/

type-check:
	mypy src/

# Development
run:
	python -m saas_app.main

docs:
	@echo "Starting server and opening documentation..."
	@echo "Swagger UI: http://localhost:8001/docs"
	@echo "ReDoc: http://localhost:8001/redoc"
	python -m saas_app.main

demo:
	@echo "Running demo workflow..."
	@echo "This will demonstrate the API functionality"
	@echo "Make sure the server is running first with 'make run'"

# Build and Distribution
build:
	pip wheel . --no-deps --wheel-dir dist/
	@echo "Wheel built in dist/"
	@ls -la dist/

clean:
	rm -rf build/ dist/ *.egg-info/
	find . -type d -name __pycache__ -exec rm -rf {} +
	find . -type f -name "*.pyc" -delete

# Test the built wheel
test-wheel: build
	@echo "Testing wheel installation..."
	pip install dist/task_management_saas-1.0.0-py3-none-any.whl --force-reinstall
	@echo "Testing console script..."
	which task-saas
	@echo "Wheel installation successful!"

# Quality check pipeline
quality: format type-check lint test
	@echo "All quality checks passed!"

# Demo commands
demo-register:
	@echo "Registering demo user..."
	curl -X POST "http://localhost:8001/auth/register" \
		-H "Content-Type: application/json" \
		-d '{"username": "demouser", "email": "demo@example.com", "password": "demo123", "full_name": "Demo User"}'

demo-login:
	@echo "Logging in demo user..."
	curl -X POST "http://localhost:8001/auth/login" \
		-H "Content-Type: application/json" \
		-d '{"username": "demouser", "password": "demo123"}'
