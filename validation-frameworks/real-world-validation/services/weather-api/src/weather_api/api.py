"""FastAPI application and route definitions.

This module defines the FastAPI application and all API endpoints
for the weather service.
"""

from fastapi import FastAPI, HTTPException, Query
from fastapi.responses import JSONResponse

from .models import ErrorResponse, WeatherResponse
from .service import APIKeyError, CityNotFoundError, WeatherService, WeatherServiceError

# Create FastAPI application
app = FastAPI(
    title="Weather API",
    description="""
    Simple Weather API service for MIRI validation testing.

    This API provides current weather information for cities worldwide.
    It can operate in two modes:
    - **Live mode**: Uses OpenWeatherMap API (requires API key)
    - **Mock mode**: Returns realistic test data (no API key needed)

    ## Features
    - Get current weather by city name
    - Support for country specification
    - Multiple temperature units (metric, imperial, kelvin)
    - Comprehensive error handling
    - Rich OpenAPI documentation

    ## Authentication
    No authentication required. API key is only needed for live weather data.
    """,
    version="1.0.0",
    contact={
        "name": "MIRI Team",
        "email": "team@miri.io",
        "url": "https://github.com/miri-standard/weather-api",
    },
    license_info={"name": "MIT", "url": "https://opensource.org/licenses/MIT"},
    docs_url="/docs",
    redoc_url="/redoc",
)

# Initialize weather service
weather_service = WeatherService()


@app.get("/", summary="API Information")
async def root() -> dict:
    """Get basic API information.

    Returns:
        Basic API information including version and documentation links.

    Example:
        ```bash
        curl http://localhost:8000/
        ```
    """
    return {
        "name": "Weather API",
        "version": "1.0.0",
        "description": "Simple Weather API service for MIRI validation testing",
        "docs": "/docs",
        "redoc": "/redoc",
    }


@app.get("/health", summary="Health Check")
async def health_check() -> dict:
    """Health check endpoint.

    Returns:
        Health status of the API service.

    Example:
        ```bash
        curl http://localhost:8000/health
        ```
    """
    return {"status": "healthy", "service": "weather-api", "version": "1.0.0"}


@app.get(
    "/weather/current",
    response_model=WeatherResponse,
    summary="Get Current Weather",
    description="Get current weather information for a specified city",
    responses={
        200: {"description": "Current weather data", "model": WeatherResponse},
        404: {"description": "City not found", "model": ErrorResponse},
        400: {"description": "Invalid request parameters", "model": ErrorResponse},
        500: {"description": "Service error", "model": ErrorResponse},
    },
)
async def get_current_weather(
    city: str = Query(
        ...,
        description="Name of the city",
        example="London",
        min_length=1,
        max_length=100,
    ),
    country: str = Query(
        None,
        description="ISO 3166-1 alpha-2 country code (optional)",
        example="GB",
        min_length=2,
        max_length=2,
    ),
    units: str = Query(
        default="metric",
        description="Temperature units",
        example="metric",
        regex="^(metric|imperial|kelvin)$",
    ),
) -> WeatherResponse:
    """Get current weather for a city.

    Retrieve current weather information for the specified city.
    Optionally specify a country code for more precise results.

    Args:
        city: Name of the city to get weather for
        country: Optional ISO 3166-1 alpha-2 country code
        units: Temperature units (metric, imperial, or kelvin)

    Returns:
        Current weather data including temperature, humidity, pressure, and conditions

    Raises:
        HTTPException: 404 if city not found, 400 for invalid parameters, 500 for service errors

    Example:
        ```bash
        # Get weather for London, UK
        curl "http://localhost:8000/weather/current?city=London&country=GB"

        # Get weather for New York in Fahrenheit
        curl "http://localhost:8000/weather/current?city=New York&units=imperial"

        # Get weather for Tokyo (country optional)
        curl "http://localhost:8000/weather/current?city=Tokyo"
        ```

    Response Example:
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
    """
    try:
        weather_data = await weather_service.get_current_weather(city, country, units)
        return weather_data

    except CityNotFoundError as e:
        raise HTTPException(
            status_code=404,
            detail={
                "error": "CITY_NOT_FOUND",
                "message": str(e),
                "details": {"city": city, "country": country},
            },
        )

    except APIKeyError as e:
        raise HTTPException(
            status_code=500,
            detail={
                "error": "API_KEY_ERROR",
                "message": str(e),
                "details": {"note": "Service operating in mock mode"},
            },
        )

    except WeatherServiceError as e:
        raise HTTPException(
            status_code=500,
            detail={"error": "SERVICE_ERROR", "message": str(e), "details": {}},
        )


@app.exception_handler(Exception)
async def global_exception_handler(request, exc: Exception) -> JSONResponse:
    """Global exception handler for unhandled errors."""
    return JSONResponse(
        status_code=500,
        content={
            "error": "INTERNAL_SERVER_ERROR",
            "message": "An unexpected error occurred",
            "details": {"type": type(exc).__name__},
        },
    )
