"""Weather service implementation.

This module contains the core business logic for weather data retrieval.
In a real application, this would integrate with external weather APIs.
For testing purposes, it generates realistic mock data.
"""

import random
from datetime import datetime, UTC
from typing import Dict, List

from .models import WeatherResponse


class WeatherService:
    """Weather data service.
    
    Provides weather information for cities. This is a mock implementation
    that generates realistic weather data for testing purposes.
    """
    
    # Mock weather conditions for realistic testing
    _weather_conditions: List[str] = [
        "Clear sky",
        "Partly cloudy", 
        "Cloudy",
        "Light rain",
        "Heavy rain",
        "Snow",
        "Thunderstorm",
        "Fog",
        "Windy",
        "Sunny"
    ]
    
    # Temperature ranges by country (rough approximations for testing)
    _temp_ranges: Dict[str, tuple[float, float]] = {
        "US": (-10, 35),
        "GB": (0, 25),
        "CA": (-20, 30),
        "AU": (5, 40),
        "DE": (-5, 30),
        "FR": (0, 35),
        "IT": (5, 35),
        "ES": (5, 40),
        "JP": (-5, 35),
        "IN": (15, 45),
    }
    
    def __init__(self) -> None:
        """Initialize the weather service."""
        pass
    
    async def get_weather(self, city: str, country: str = "US") -> WeatherResponse:
        """Get weather information for a city.
        
        Args:
            city: Name of the city
            country: Country code (ISO 3166-1 alpha-2)
            
        Returns:
            WeatherResponse with current weather information
            
        Raises:
            ValueError: If city or country parameters are invalid
        """
        if not city or not city.strip():
            raise ValueError("City name cannot be empty")
            
        if not country or len(country) != 2:
            raise ValueError("Country code must be 2 characters")
            
        # Normalize inputs
        city = city.strip().title()
        country = country.upper()
        
        # Seed random based on city+country for consistent results
        seed_string = f"{city}_{country}"
        random.seed(hash(seed_string) % 2**32)
        
        # Generate realistic mock weather data
        temp_range = self._temp_ranges.get(country, (-10, 35))
        temperature = round(random.uniform(temp_range[0], temp_range[1]), 1)
        
        humidity = random.randint(30, 90)
        wind_speed = round(random.uniform(0, 25), 1)
        description = random.choice(self._weather_conditions)
        
        return WeatherResponse(
            city=city,
            country=country,
            temperature=temperature,
            description=description,
            humidity=humidity,
            wind_speed=wind_speed,
            timestamp=datetime.now(UTC)
        )
    
    async def health_check(self) -> bool:
        """Perform a health check of the weather service.
        
        Returns:
            True if service is healthy, False otherwise
        """
        # In a real service, this might check external API connectivity
        # For testing, we'll always return healthy
        return True
