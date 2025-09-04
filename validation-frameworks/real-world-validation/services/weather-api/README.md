# Weather API Service

A simple FastAPI weather service designed for MIRI validation testing. This service demonstrates a clean, well-structured Python package that follows modern development practices.

## Features

- **Simple Weather API**: Get weather information by city and country
- **FastAPI Framework**: Modern, fast (high-performance) web framework
- **Type Safety**: Full type hints with Pydantic models
- **Comprehensive Documentation**: Auto-generated API docs with FastAPI
- **Testing Ready**: Pytest setup with async support
- **Production Ready**: Uvicorn ASGI server integration

## API Endpoints

### GET /weather
Get current weather for a location.

**Query Parameters:**
- `city` (str): City name (required)
- `country` (str): Country code (optional, defaults to "US")

**Response:**
```json
{
  "city": "San Francisco",
  "country": "US",
  "temperature": 18.5,
  "description": "Partly cloudy",
  "humidity": 65,
  "wind_speed": 12.3,
  "timestamp": "2024-01-31T10:30:00Z"
}
```

### GET /health
Health check endpoint.

**Response:**
```json
{
  "status": "healthy",
  "timestamp": "2024-01-31T10:30:00Z"
}
```

## Installation

```bash
# Install dependencies
poetry install

# Run the server
poetry run weather-api

# Or run directly
poetry run uvicorn weather_api.main:app --reload
```

## Development

```bash
# Run tests
poetry run pytest

# Format code
poetry run black .
poetry run isort .

# Lint code
poetry run ruff check .
poetry run mypy .
```

## Building

```bash
# Build wheel
poetry build

# The wheel will be available in dist/
ls dist/weather_api_service-*.whl
```

## MIRI Validation

This service is designed to test MIRI-py validation capabilities:

1. **Standard Package**: Built with poetry following Python packaging standards
2. **Clean Structure**: Well-organized code with proper module structure
3. **Type Safety**: Comprehensive type hints and Pydantic models
4. **Documentation**: Complete docstrings and API documentation
5. **Testing**: Proper test structure and coverage

Use with MIRI tools:

```bash
# Build the wheel
poetry build

# Validate with MIRI
miri lint dist/weather_api_service-*.whl

# Generate MIRI metadata
miri generate ./weather_api/
```

## License

MIT License - see LICENSE file for details.