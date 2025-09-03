# Weather API

Simple Weather API service for MIRI validation testing.

## Overview

This FastAPI-based service provides current weather information for cities worldwide. It demonstrates best practices for API development and serves as a test case for MIRI (Machine-Readable Interface) standard compliance tools.

## Features

- 🌤️ **Current Weather**: Get real-time weather data for any city
- 🌍 **Global Coverage**: Support for cities worldwide with optional country specification
- 📊 **Multiple Units**: Temperature in Celsius, Fahrenheit, or Kelvin
- 🔄 **Dual Mode**: Live data (with API key) or mock data (for testing)
- 📚 **Rich Documentation**: Comprehensive OpenAPI/Swagger documentation
- ✅ **Type Safety**: Full type hints and Pydantic validation
- 🚀 **Production Ready**: Professional error handling and logging

## Quick Start

### Installation

```bash
# Install with pip
pip install weather-api

# Or install from source
cd weather-api
pip install -e .
```

### Running the Service

```bash
# Using the console script
weather-api

# Or directly with Python
python -m weather_api.main

# Or with uvicorn
uvicorn weather_api.api:app --reload
```

The API will be available at `http://localhost:8000`

### API Documentation

- **Swagger UI**: http://localhost:8000/docs
- **ReDoc**: http://localhost:8000/redoc

## Usage Examples

### Basic Weather Query

```bash
# Get weather for London, UK
curl "http://localhost:8000/weather/current?city=London&country=GB"
```

### Different Temperature Units

```bash
# Celsius (default)
curl "http://localhost:8000/weather/current?city=Tokyo&units=metric"

# Fahrenheit
curl "http://localhost:8000/weather/current?city=New York&units=imperial"

# Kelvin
curl "http://localhost:8000/weather/current?city=Paris&units=kelvin"
```

### Python Client Example

```python
import httpx
import asyncio

async def get_weather():
    async with httpx.AsyncClient() as client:
        response = await client.get(
            "http://localhost:8000/weather/current",
            params={"city": "London", "country": "GB"}
        )
        weather = response.json()
        print(f"Temperature in {weather['city']}: {weather['weather']['temperature']}°C")

asyncio.run(get_weather())
```

## Configuration

### Environment Variables

- `OPENWEATHERMAP_API_KEY`: OpenWeatherMap API key for live data (optional)

### Mock Mode vs Live Mode

**Mock Mode** (default, no API key needed):
- Returns realistic test data for London, New York, and Tokyo
- Perfect for development and testing
- No external dependencies

**Live Mode** (requires API key):
- Real weather data from OpenWeatherMap
- Global city coverage
- Set `OPENWEATHERMAP_API_KEY` environment variable

## API Reference

### GET /weather/current

Get current weather for a city.

**Parameters:**
- `city` (required): City name (e.g., "London")
- `country` (optional): ISO 3166-1 alpha-2 country code (e.g., "GB")
- `units` (optional): Temperature units - "metric", "imperial", or "kelvin"

**Response:**
```json
{
    "city": "London",
    "country": "GB",
    "coordinates": {"lat": 51.5074, "lon": -0.1278},
    "weather": {
        "temperature": 15.5,
        "feels_like": 18.0,
        "humidity": 72,
        "pressure": 1013,
        "description": "partly cloudy",
        "icon": "02d"
    },
    "timestamp": "2024-01-15T14:30:00Z",
    "units": "metric"
}
```

### GET /health

Health check endpoint.

### GET /

API information and documentation links.

## Development

### Setup

```bash
# Clone and install in development mode
git clone <repository-url>
cd weather-api
pip install -e ".[dev]"
```

### Running Tests

```bash
pytest
```

### Code Quality

```bash
# Format code
black src/ tests/

# Sort imports
isort src/ tests/

# Type checking
mypy src/

# Run all checks
pre-commit run --all-files
```

## Building Distribution

### Create Wheel

```bash
# Using pip
pip wheel . --no-deps

# Using poetry (if available)
poetry build
```

### Test Installation

```bash
# Install the wheel
pip install dist/weather_api-1.0.0-py3-none-any.whl

# Test the service
weather-api
```

## MIRI Compliance

This package is designed to demonstrate MIRI standard compliance:

- ✅ **Rich Type Hints**: Complete type annotations
- ✅ **Comprehensive Docstrings**: Detailed documentation with examples
- ✅ **Pydantic Models**: Strong data validation
- ✅ **OpenAPI Schema**: Auto-generated API documentation
- ✅ **Professional Structure**: Standard Python package layout
- ✅ **Error Handling**: Structured error responses
- ✅ **Testing Ready**: Comprehensive test coverage support

## License

MIT License - see LICENSE file for details.

## Contributing

1. Fork the repository
2. Create a feature branch
3. Make your changes
4. Add tests
5. Run the test suite
6. Submit a pull request

## Support

For issues and questions:
- GitHub Issues: [Create an issue](https://github.com/miri-standard/weather-api/issues)
- Email: team@miri.io
