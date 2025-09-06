# Weather API Service v1.1.0

[![MIRI Standard](https://img.shields.io/badge/MIRI-v0.2.0-green.svg)](https://miri-standard.org)
[![Python](https://img.shields.io/badge/python-3.8+-blue.svg)](https://python.org)
[![FastAPI](https://img.shields.io/badge/FastAPI-0.104+-teal.svg)](https://fastapi.tiangolo.com)
[![License](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)

A comprehensive FastAPI-based weather service designed for MIRI Standard validation and autonomous agent interaction. This service provides current weather information with rich OpenAPI documentation, comprehensive error handling, and agent-friendly metadata.

## 🌟 Features

### Core Functionality
- **Real-time Weather Data**: Get current weather information for any city worldwide
- **Dual Operation Modes**: Live data (with API key) or mock data (for testing)
- **Multiple Temperature Units**: Celsius, Fahrenheit, and Kelvin support
- **Comprehensive Error Handling**: Structured error responses with actionable guidance

### MIRI Standard Compliance
- **OpenAPI 3.0 Specification**: Complete API documentation with examples
- **Agent-Friendly Metadata**: Structured metadata for autonomous agent interaction
- **Usage Patterns**: Documented common workflows and integration examples
- **Error Recovery Guidance**: Detailed error handling and retry strategies

### Developer Experience
- **Interactive Documentation**: Swagger UI and ReDoc interfaces
- **Type Safety**: Full Pydantic model validation
- **Comprehensive Testing**: Unit and integration test coverage
- **Docker Support**: Containerized deployment ready

## 🚀 Quick Start

### Prerequisites
- Python 3.8+
- Poetry (recommended) or pip
- Optional: OpenWeatherMap API key for live data

### Installation

```bash
# Clone the repository
git clone https://github.com/miri-standard/weather-api-service.git
cd weather-api-service

# Install dependencies with Poetry
poetry install

# Or with pip
pip install -e .
```

### Running the Service

```bash
# Development mode with hot reload
poetry run weather-api

# Or directly with uvicorn
poetry run uvicorn weather_api.api:app --reload --host 0.0.0.0 --port 8000
```

The service will be available at:
- **API**: http://localhost:8000
- **Interactive Docs**: http://localhost:8000/docs
- **ReDoc**: http://localhost:8000/redoc
- **OpenAPI Spec**: http://localhost:8000/docs/api/openapi.json

## 📖 API Documentation

### Endpoints

#### `GET /` - Service Information
Returns basic service information and navigation links.

**Response:**
```json
{
  "message": "Welcome to the Weather API Service",
  "version": "1.1.0",
  "docs": "/docs",
  "health": "/health",
  "weather": "/weather?city=London&country=GB"
}
```

#### `GET /health` - Health Check
Returns the current health status of the service.

**Response:**
```json
{
  "status": "healthy",
  "timestamp": "2024-01-31T10:30:00Z"
}
```

#### `GET /weather` - Get Weather Data
Retrieves current weather information for a specified city.

**Parameters:**
- `city` (required): Name of the city (1-100 characters)
- `country` (optional): ISO 3166-1 alpha-2 country code (default: "US")

**Example Request:**
```bash
curl "http://localhost:8000/weather?city=London&country=GB"
```

**Example Response:**
```json
{
  "city": "London",
  "country": "GB",
  "temperature": 18.5,
  "description": "Partly cloudy",
  "humidity": 65,
  "wind_speed": 12.3,
  "timestamp": "2024-01-31T10:30:00Z"
}
```

### Error Handling

The API uses structured error responses following RFC 7807 standards:

#### Common Error Responses

**400 Bad Request - Invalid Parameters:**
```json
{
  "type": "validation_error",
  "title": "Validation Error",
  "detail": "Invalid input parameters",
  "status": 400,
  "errors": [
    {
      "field": "city",
      "message": "City name must be between 1 and 100 characters"
    }
  ]
}
```

**404 Not Found - City Not Found:**
```json
{
  "type": "city_not_found",
  "title": "City Not Found",
  "detail": "The specified city could not be found",
  "status": 404,
  "city": "InvalidCity",
  "suggestions": [
    "Check the city name spelling",
    "Try including the country code",
    "Use a major city name in the area"
  ]
}
```

**500 Internal Server Error:**
```json
{
  "type": "internal_error",
  "title": "Internal Server Error",
  "detail": "An unexpected error occurred",
  "status": 500,
  "correlation_id": "abc123-def456-ghi789"
}
```

## 🤖 Agent Integration Guide

### Authentication
No authentication is required for basic usage. For live weather data, set the `OPENWEATHER_API_KEY` environment variable.

### Rate Limiting
- **Default**: 100 requests per minute per IP
- **Burst**: 10 requests per second
- **Headers**: Rate limit information included in response headers

### Error Recovery Strategies

#### Retry Logic
```python
import asyncio
import httpx
from typing import Optional

async def get_weather_with_retry(
    city: str, 
    country: str = "US", 
    max_retries: int = 3
) -> Optional[dict]:
    """Get weather data with exponential backoff retry."""
    
    async with httpx.AsyncClient() as client:
        for attempt in range(max_retries):
            try:
                response = await client.get(
                    "http://localhost:8000/weather",
                    params={"city": city, "country": country},
                    timeout=10.0
                )
                
                if response.status_code == 200:
                    return response.json()
                elif response.status_code == 429:  # Rate limited
                    retry_after = int(response.headers.get("Retry-After", 60))
                    await asyncio.sleep(retry_after)
                elif response.status_code >= 500:  # Server error
                    if attempt < max_retries - 1:
                        await asyncio.sleep(2 ** attempt)  # Exponential backoff
                    continue
                else:
                    # Client error, don't retry
                    return None
                    
            except httpx.TimeoutException:
                if attempt < max_retries - 1:
                    await asyncio.sleep(2 ** attempt)
                continue
                
    return None
```

#### Circuit Breaker Pattern
```python
import time
from enum import Enum
from typing import Optional

class CircuitState(Enum):
    CLOSED = "closed"
    OPEN = "open"
    HALF_OPEN = "half_open"

class WeatherAPICircuitBreaker:
    """Circuit breaker for Weather API calls."""
    
    def __init__(self, failure_threshold: int = 5, recovery_timeout: int = 60):
        self.failure_threshold = failure_threshold
        self.recovery_timeout = recovery_timeout
        self.failure_count = 0
        self.last_failure_time = 0
        self.state = CircuitState.CLOSED
    
    async def call_weather_api(self, city: str, country: str = "US") -> Optional[dict]:
        """Make weather API call with circuit breaker protection."""
        
        if self.state == CircuitState.OPEN:
            if time.time() - self.last_failure_time > self.recovery_timeout:
                self.state = CircuitState.HALF_OPEN
            else:
                raise Exception("Circuit breaker is OPEN")
        
        try:
            # Make API call here
            result = await get_weather_with_retry(city, country)
            
            if result:
                # Success - reset circuit breaker
                self.failure_count = 0
                self.state = CircuitState.CLOSED
                return result
            else:
                self._record_failure()
                return None
                
        except Exception as e:
            self._record_failure()
            raise e
    
    def _record_failure(self):
        """Record a failure and update circuit breaker state."""
        self.failure_count += 1
        self.last_failure_time = time.time()
        
        if self.failure_count >= self.failure_threshold:
            self.state = CircuitState.OPEN
```

### Batch Processing
```python
import asyncio
from typing import List, Dict

async def get_weather_batch(cities: List[Dict[str, str]]) -> List[Dict]:
    """Get weather data for multiple cities concurrently."""
    
    async def fetch_city_weather(city_info: Dict[str, str]) -> Dict:
        result = await get_weather_with_retry(
            city_info["city"], 
            city_info.get("country", "US")
        )
        return {
            "input": city_info,
            "weather": result,
            "success": result is not None
        }
    
    # Process cities concurrently with rate limiting
    semaphore = asyncio.Semaphore(5)  # Max 5 concurrent requests
    
    async def rate_limited_fetch(city_info):
        async with semaphore:
            return await fetch_city_weather(city_info)
    
    tasks = [rate_limited_fetch(city) for city in cities]
    return await asyncio.gather(*tasks)

# Usage example
cities = [
    {"city": "London", "country": "GB"},
    {"city": "New York", "country": "US"},
    {"city": "Tokyo", "country": "JP"},
    {"city": "Sydney", "country": "AU"}
]

results = await get_weather_batch(cities)
```

## 🧪 Testing

### Running Tests
```bash
# Run all tests
poetry run pytest

# Run with coverage
poetry run pytest --cov=weather_api --cov-report=html

# Run specific test categories
poetry run pytest -m unit        # Unit tests only
poetry run pytest -m integration # Integration tests only
```

### Test Categories
- **Unit Tests**: Test individual components and functions
- **Integration Tests**: Test API endpoints and service integration
- **Performance Tests**: Load testing and response time validation

### Example Test Usage
```python
import pytest
from httpx import AsyncClient
from weather_api.api import app

@pytest.mark.asyncio
async def test_weather_endpoint():
    """Test weather endpoint with valid city."""
    async with AsyncClient(app=app, base_url="http://test") as client:
        response = await client.get("/weather?city=London&country=GB")
        
        assert response.status_code == 200
        data = response.json()
        
        assert data["city"] == "London"
        assert data["country"] == "GB"
        assert "temperature" in data
        assert "description" in data
```

## 🐳 Docker Deployment

### Building the Image
```bash
# Build the Docker image
docker build -t weather-api:1.1.0 .

# Run the container
docker run -p 8000:8000 weather-api:1.1.0
```

### Docker Compose
```yaml
version: '3.8'
services:
  weather-api:
    build: .
    ports:
      - "8000:8000"
    environment:
      - OPENWEATHER_API_KEY=${OPENWEATHER_API_KEY}
    healthcheck:
      test: ["CMD", "curl", "-f", "http://localhost:8000/health"]
      interval: 30s
      timeout: 10s
      retries: 3
```

## 🔧 Configuration

### Environment Variables
- `OPENWEATHER_API_KEY`: API key for live weather data (optional)
- `LOG_LEVEL`: Logging level (DEBUG, INFO, WARNING, ERROR)
- `CORS_ORIGINS`: Allowed CORS origins (comma-separated)
- `RATE_LIMIT_PER_MINUTE`: Rate limit per minute (default: 100)

### Configuration Example
```bash
export OPENWEATHER_API_KEY="your-api-key-here"
export LOG_LEVEL="INFO"
export CORS_ORIGINS="http://localhost:3000,https://yourdomain.com"
export RATE_LIMIT_PER_MINUTE="200"
```

## 📊 Monitoring and Observability

### Health Checks
The service provides comprehensive health checks:
- **Liveness**: Basic service availability
- **Readiness**: Service ready to handle requests
- **Dependency Health**: External API connectivity

### Metrics
Available metrics (when monitoring is enabled):
- Request count and response times
- Error rates by endpoint
- External API call success rates
- Active connection counts

### Logging
Structured JSON logging with:
- Request/response correlation IDs
- Performance metrics
- Error details and stack traces
- Security events

## 🤝 Contributing

### Development Setup
```bash
# Clone and setup
git clone https://github.com/miri-standard/weather-api-service.git
cd weather-api-service
poetry install --with dev

# Install pre-commit hooks
poetry run pre-commit install

# Run quality checks
poetry run ruff check .
poetry run ruff format .
poetry run mypy .
```

### Code Quality Standards
- **Type Hints**: All functions must have type annotations
- **Documentation**: Comprehensive docstrings for all public APIs
- **Testing**: Minimum 90% test coverage required
- **Linting**: Code must pass ruff and mypy checks

## 📄 License

This project is licensed under the MIT License - see the [LICENSE](LICENSE) file for details.

## 🔗 Links

- **MIRI Standard**: https://miri-standard.org
- **OpenAPI Specification**: [docs/api/openapi.json](docs/api/openapi.json)
- **Issue Tracker**: https://github.com/miri-standard/weather-api-service/issues
- **Documentation**: https://weather-api-docs.miri-standard.org

## 📈 Version History

### v1.1.0 (Current)
- Enhanced MIRI v0.2.0 compliance
- Comprehensive OpenAPI documentation
- Improved error handling with RFC 7807 support
- Agent integration examples and patterns
- Enhanced testing and monitoring capabilities

### v1.0.0
- Initial release with basic weather functionality
- FastAPI implementation with Pydantic models
- Basic OpenAPI documentation
- Health check endpoints