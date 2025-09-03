# Weather API Makefile
# Development and build automation for the Weather API service

.PHONY: install dev-install test lint format type-check build clean run docs help

# Default target
help:
	@echo "Weather API - Available targets:"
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
	@echo "  help         Show this help message"

# Installation
install:
	pip install .

dev-install:
	pip install -e ".[dev]"

# Testing and Quality
test:
	pytest -v --cov=weather_api --cov-report=term-missing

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
	python -m weather_api.main

docs:
	@echo "Starting server and opening documentation..."
	@echo "Swagger UI: http://localhost:8000/docs"
	@echo "ReDoc: http://localhost:8000/redoc"
	python -m weather_api.main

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
	pip install dist/weather_api-1.0.0-py3-none-any.whl --force-reinstall
	@echo "Testing console script..."
	which weather-api
	@echo "Wheel installation successful!"

# Quality check pipeline
quality: format type-check lint test
	@echo "All quality checks passed!"
