"""Main FastAPI application for the Weather API service.

This module defines the FastAPI application, routes, and startup configuration.
It serves as the entry point for the weather service.
"""

import sys
from datetime import datetime, UTC
from typing import Optional

import uvicorn
from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware

from .models import HealthResponse, WeatherResponse
from .service import WeatherService

# Application metadata
app = FastAPI(
    title="Weather API Service",
    description="A simple weather API for MIRI validation testing",
    version="1.0.0",
    contact={
        "name": "MIRI Validation Team",
        "email": "test@example.com",
    },
    license_info={
        "name": "MIT",
        "url": "https://opensource.org/licenses/MIT",
    },
    docs_url="/docs",
    redoc_url="/redoc",
)

# Add CORS middleware for development
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Initialize weather service
weather_service = WeatherService()


@app.get("/health", response_model=HealthResponse, tags=["Health"])
async def health_check() -> HealthResponse:
    """Health check endpoint.
    
    Returns the current health status of the service.
    
    Returns:
        HealthResponse: Current health status and timestamp
    """
    is_healthy = await weather_service.health_check()
    status = "healthy" if is_healthy else "unhealthy"
    
    return HealthResponse(
        status=status,
        timestamp=datetime.now(UTC)
    )


@app.get("/weather", response_model=WeatherResponse, tags=["Weather"])
async def get_weather(
    city: str = Query(..., description="Name of the city", min_length=1, max_length=100),
    country: Optional[str] = Query("US", description="Country code (ISO 3166-1 alpha-2)", min_length=2, max_length=2)
) -> WeatherResponse:
    """Get current weather information for a city.
    
    Args:
        city: Name of the city to get weather for
        country: Country code (ISO 3166-1 alpha-2), defaults to "US"
        
    Returns:
        WeatherResponse: Current weather information
        
    Raises:
        HTTPException: If city or country parameters are invalid
    """
    try:
        weather_data = await weather_service.get_weather(city, country or "US")
        return weather_data
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=500, detail="Internal server error")


@app.get("/", tags=["Root"])
async def root() -> dict[str, str]:
    """Root endpoint with basic service information.
    
    Returns:
        Basic service information and links
    """
    return {
        "message": "Welcome to the Weather API Service",
        "version": "1.0.0",
        "docs": "/docs",
        "health": "/health",
        "weather": "/weather?city=London&country=GB"
    }


def start_server() -> None:
    """Start the weather API server.
    
    This is the entry point called by the poetry script.
    """
    uvicorn.run(
        "weather_api.main:app",
        host="0.0.0.0",
        port=8000,
        reload=True,
        access_log=True,
    )


if __name__ == "__main__":
    # Allow running directly with python -m weather_api.main
    start_server()
