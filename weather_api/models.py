"""Data models for the Weather API.

This module defines Pydantic models for API requests and responses,
ensuring type safety and automatic validation.
"""

from datetime import datetime
from typing import Optional

from pydantic import BaseModel, Field, ConfigDict


class WeatherResponse(BaseModel):
    """Weather information response model.
    
    Represents current weather conditions for a specific location.
    """
    
    city: str = Field(..., description="City name", min_length=1, max_length=100)
    country: str = Field(..., description="Country code (ISO 3166-1 alpha-2)", min_length=2, max_length=2)
    temperature: float = Field(..., description="Temperature in Celsius", ge=-50, le=60)
    description: str = Field(..., description="Weather description", max_length=200)
    humidity: int = Field(..., description="Humidity percentage", ge=0, le=100)
    wind_speed: float = Field(..., description="Wind speed in km/h", ge=0, le=200)
    timestamp: datetime = Field(..., description="Timestamp of weather data")
    
    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "city": "San Francisco",
                "country": "US",
                "temperature": 18.5,
                "description": "Partly cloudy",
                "humidity": 65,
                "wind_speed": 12.3,
                "timestamp": "2024-01-31T10:30:00Z"
            }
        }
    )


class HealthResponse(BaseModel):
    """Health check response model.
    
    Simple model for health check endpoint responses.
    """
    
    status: str = Field(..., description="Health status", pattern="^(healthy|unhealthy)$")
    timestamp: datetime = Field(..., description="Health check timestamp")
    
    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "status": "healthy",
                "timestamp": "2024-01-31T10:30:00Z"
            }
        }
    )


class WeatherQuery(BaseModel):
    """Weather query parameters model.
    
    Validates query parameters for weather requests.
    """
    
    city: str = Field(..., description="City name", min_length=1, max_length=100)
    country: Optional[str] = Field("US", description="Country code (ISO 3166-1 alpha-2)", min_length=2, max_length=2)
    
    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "city": "London",
                "country": "GB"
            }
        }
    )
