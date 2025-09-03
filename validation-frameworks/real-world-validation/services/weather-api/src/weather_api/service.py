"""Weather service implementation.

This module provides the core weather service functionality,
including integration with external weather APIs and mock data generation.
"""

import os
from datetime import datetime
from typing import Optional

import httpx
from pydantic import ValidationError

from .models import WeatherData, WeatherRequest, WeatherResponse


class WeatherServiceError(Exception):
    """Base exception for weather service errors."""

    pass


class CityNotFoundError(WeatherServiceError):
    """Raised when the requested city cannot be found."""

    pass


class APIKeyError(WeatherServiceError):
    """Raised when the API key is invalid or missing."""

    pass


class WeatherService:
    """Weather service for retrieving current weather information.

    This service can operate in two modes:
    1. Live mode: Uses OpenWeatherMap API with a valid API key
    2. Mock mode: Returns realistic mock data for testing

    Attributes:
        api_key: OpenWeatherMap API key (optional)
        base_url: OpenWeatherMap API base URL
        timeout: HTTP request timeout in seconds

    Example:
        ```python
        # With API key (live mode)
        service = WeatherService(api_key="your-api-key")
        weather = await service.get_current_weather("London", "GB")

        # Mock mode (no API key)
        service = WeatherService()
        weather = await service.get_current_weather("London", "GB")
        ```
    """

    def __init__(self, api_key: Optional[str] = None, timeout: int = 10) -> None:
        """Initialize the weather service.

        Args:
            api_key: OpenWeatherMap API key. If not provided, will use
                    OPENWEATHERMAP_API_KEY environment variable or fall back to mock mode.
            timeout: HTTP request timeout in seconds
        """
        self.api_key = api_key or os.getenv("OPENWEATHERMAP_API_KEY")
        self.base_url = "https://api.openweathermap.org/data/2.5"
        self.timeout = timeout
        self._mock_mode = self.api_key is None

    async def get_current_weather(
        self, city: str, country: Optional[str] = None, units: str = "metric"
    ) -> WeatherResponse:
        """Get current weather for a city.

        Args:
            city: Name of the city
            country: Optional ISO 3166-1 alpha-2 country code
            units: Temperature units (metric, imperial, or kelvin)

        Returns:
            WeatherResponse with current weather data

        Raises:
            CityNotFoundError: If the city cannot be found
            APIKeyError: If the API key is invalid (live mode only)
            WeatherServiceError: For other service errors

        Example:
            ```python
            service = WeatherService()

            # Get weather for London, UK
            weather = await service.get_current_weather("London", "GB")
            print(f"Temperature: {weather.weather.temperature}°C")

            # Get weather for New York (US assumed)
            weather = await service.get_current_weather("New York")
            print(f"Condition: {weather.weather.description}")
            ```
        """
        # Validate input
        try:
            request = WeatherRequest(city=city, country=country, units=units)
        except ValidationError as e:
            raise WeatherServiceError(f"Invalid request parameters: {e}")

        if self._mock_mode:
            return await self._get_mock_weather(request)
        else:
            return await self._get_live_weather(request)

    async def _get_live_weather(self, request: WeatherRequest) -> WeatherResponse:
        """Get weather data from OpenWeatherMap API."""
        if not self.api_key:
            raise APIKeyError("API key is required for live weather data")

        # Build query parameters
        params = {
            "q": (
                f"{request.city},{request.country}" if request.country else request.city
            ),
            "appid": self.api_key,
            "units": request.units,
        }

        # Make API request
        async with httpx.AsyncClient(timeout=self.timeout) as client:
            try:
                response = await client.get(f"{self.base_url}/weather", params=params)
                response.raise_for_status()
                data = response.json()
            except httpx.HTTPStatusError as e:
                if e.response.status_code == 404:
                    raise CityNotFoundError(f"City '{request.city}' not found")
                elif e.response.status_code == 401:
                    raise APIKeyError("Invalid API key")
                else:
                    raise WeatherServiceError(f"API request failed: {e}")
            except httpx.RequestError as e:
                raise WeatherServiceError(f"Network error: {e}")

        # Parse response
        try:
            weather_data = WeatherData(
                temperature=data["main"]["temp"],
                feels_like=data["main"]["feels_like"],
                humidity=data["main"]["humidity"],
                pressure=data["main"]["pressure"],
                description=data["weather"][0]["description"],
                icon=data["weather"][0]["icon"],
            )

            return WeatherResponse(
                city=data["name"],
                country=data["sys"]["country"],
                coordinates={"lat": data["coord"]["lat"], "lon": data["coord"]["lon"]},
                weather=weather_data,
                timestamp=datetime.now(),
                units=request.units,
            )
        except (KeyError, ValidationError) as e:
            raise WeatherServiceError(f"Failed to parse API response: {e}")

    async def _get_mock_weather(self, request: WeatherRequest) -> WeatherResponse:
        """Generate realistic mock weather data for testing."""
        # Mock data for known cities
        mock_cities = {
            "london": {
                "name": "London",
                "country": "GB",
                "coordinates": {"lat": 51.5074, "lon": -0.1278},
                "weather": {
                    "temperature": 15.5,
                    "feels_like": 18.0,
                    "humidity": 72,
                    "pressure": 1013,
                    "description": "partly cloudy",
                    "icon": "02d",
                },
            },
            "new york": {
                "name": "New York",
                "country": "US",
                "coordinates": {"lat": 40.7128, "lon": -74.0060},
                "weather": {
                    "temperature": 22.0,
                    "feels_like": 25.5,
                    "humidity": 58,
                    "pressure": 1015,
                    "description": "clear sky",
                    "icon": "01d",
                },
            },
            "tokyo": {
                "name": "Tokyo",
                "country": "JP",
                "coordinates": {"lat": 35.6762, "lon": 139.6503},
                "weather": {
                    "temperature": 18.3,
                    "feels_like": 20.1,
                    "humidity": 65,
                    "pressure": 1018,
                    "description": "light rain",
                    "icon": "10d",
                },
            },
        }

        city_key = request.city.lower()
        if city_key not in mock_cities:
            raise CityNotFoundError(f"City '{request.city}' not found in mock data")

        mock_data = mock_cities[city_key]

        # Adjust temperature units if needed
        temperature = mock_data["weather"]["temperature"]
        feels_like = mock_data["weather"]["feels_like"]

        if request.units == "imperial":
            temperature = temperature * 9 / 5 + 32
            feels_like = feels_like * 9 / 5 + 32
        elif request.units == "kelvin":
            temperature = temperature + 273.15
            feels_like = feels_like + 273.15

        weather_data = WeatherData(
            temperature=round(temperature, 1),
            feels_like=round(feels_like, 1),
            humidity=mock_data["weather"]["humidity"],
            pressure=mock_data["weather"]["pressure"],
            description=mock_data["weather"]["description"],
            icon=mock_data["weather"]["icon"],
        )

        return WeatherResponse(
            city=mock_data["name"],
            country=mock_data["country"],
            coordinates=mock_data["coordinates"],
            weather=weather_data,
            timestamp=datetime.now(),
            units=request.units,
        )
