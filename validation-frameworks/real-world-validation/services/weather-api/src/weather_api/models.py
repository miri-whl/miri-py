"""Weather API data models.

This module defines the Pydantic models used throughout the Weather API
for request/response validation and documentation generation.
"""

from datetime import datetime
from typing import Optional

from pydantic import BaseModel, Field


class WeatherRequest(BaseModel):
    """Request model for weather queries.

    Attributes:
        city: Name of the city to get weather for
        country: Optional country code (ISO 3166-1 alpha-2)
        units: Temperature units (metric, imperial, or kelvin)

    Example:
        ```python
        request = WeatherRequest(
            city="London",
            country="GB",
            units="metric"
        )
        ```
    """

    city: str = Field(
        ...,
        min_length=1,
        max_length=100,
        description="Name of the city",
        examples=["London", "New York", "Tokyo"],
    )
    country: Optional[str] = Field(
        None,
        min_length=2,
        max_length=2,
        description="ISO 3166-1 alpha-2 country code",
        examples=["GB", "US", "JP"],
    )
    units: str = Field(
        default="metric",
        description="Temperature units",
        examples=["metric", "imperial", "kelvin"],
    )


class WeatherData(BaseModel):
    """Core weather information.

    Attributes:
        temperature: Current temperature
        feels_like: Perceived temperature
        humidity: Humidity percentage (0-100)
        pressure: Atmospheric pressure in hPa
        description: Weather condition description
        icon: Weather icon code

    Example:
        ```python
        weather = WeatherData(
            temperature=22.5,
            feels_like=25.0,
            humidity=65,
            pressure=1013,
            description="partly cloudy",
            icon="02d"
        )
        ```
    """

    temperature: float = Field(
        ..., description="Current temperature", examples=[22.5, 15.3, -5.0]
    )
    feels_like: float = Field(
        ..., description="Perceived temperature", examples=[25.0, 18.1, -8.0]
    )
    humidity: int = Field(
        ..., ge=0, le=100, description="Humidity percentage", examples=[65, 80, 45]
    )
    pressure: int = Field(
        ..., gt=0, description="Atmospheric pressure in hPa", examples=[1013, 1020, 995]
    )
    description: str = Field(
        ...,
        description="Weather condition description",
        examples=["clear sky", "partly cloudy", "light rain"],
    )
    icon: str = Field(
        ..., description="Weather icon code", examples=["01d", "02n", "10d"]
    )


class WeatherResponse(BaseModel):
    """Complete weather response.

    Attributes:
        city: City name
        country: Country code
        coordinates: Geographic coordinates
        weather: Current weather data
        timestamp: Response timestamp
        units: Temperature units used

    Example:
        ```python
        response = WeatherResponse(
            city="London",
            country="GB",
            coordinates={"lat": 51.5074, "lon": -0.1278},
            weather=weather_data,
            timestamp=datetime.now(),
            units="metric"
        )
        ```
    """

    city: str = Field(
        ..., description="City name", examples=["London", "New York", "Tokyo"]
    )
    country: str = Field(..., description="Country code", examples=["GB", "US", "JP"])
    coordinates: dict[str, float] = Field(
        ...,
        description="Geographic coordinates",
        examples=[{"lat": 51.5074, "lon": -0.1278}],
    )
    weather: WeatherData = Field(..., description="Current weather information")
    timestamp: datetime = Field(..., description="Response timestamp")
    units: str = Field(
        ...,
        description="Temperature units used",
        examples=["metric", "imperial", "kelvin"],
    )


class ErrorResponse(BaseModel):
    """Error response model.

    Attributes:
        error: Error type
        message: Human-readable error message
        details: Additional error details

    Example:
        ```python
        error = ErrorResponse(
            error="CITY_NOT_FOUND",
            message="City 'InvalidCity' not found",
            details={"city": "InvalidCity", "country": None}
        )
        ```
    """

    error: str = Field(
        ...,
        description="Error type code",
        examples=["CITY_NOT_FOUND", "API_KEY_INVALID", "SERVICE_UNAVAILABLE"],
    )
    message: str = Field(
        ...,
        description="Human-readable error message",
        examples=[
            "City not found",
            "Invalid API key",
            "Weather service temporarily unavailable",
        ],
    )
    details: Optional[dict] = Field(None, description="Additional error context")
