"""Tests for the weather service logic."""

import pytest

from weather_api.models import WeatherResponse
from weather_api.service import WeatherService


class TestWeatherService:
    """Test suite for WeatherService class."""
    
    def setup_method(self) -> None:
        """Set up test fixtures."""
        self.service = WeatherService()
    
    @pytest.mark.asyncio
    async def test_get_weather_success(self) -> None:
        """Test successful weather retrieval."""
        result = await self.service.get_weather("London", "GB")
        
        assert isinstance(result, WeatherResponse)
        assert result.city == "London"
        assert result.country == "GB"
        assert -50 <= result.temperature <= 60
        assert 0 <= result.humidity <= 100
        assert 0 <= result.wind_speed <= 200
        assert result.description
        assert result.timestamp
    
    @pytest.mark.asyncio
    async def test_get_weather_default_country(self) -> None:
        """Test weather retrieval with default country."""
        result = await self.service.get_weather("New York")
        
        assert result.city == "New York"
        assert result.country == "US"
    
    @pytest.mark.asyncio
    async def test_get_weather_case_normalization(self) -> None:
        """Test that city names are properly normalized."""
        result = await self.service.get_weather("london", "gb")
        
        assert result.city == "London"
        assert result.country == "GB"
    
    @pytest.mark.asyncio
    async def test_get_weather_empty_city(self) -> None:
        """Test error handling for empty city."""
        with pytest.raises(ValueError, match="City name cannot be empty"):
            await self.service.get_weather("", "US")
    
    @pytest.mark.asyncio
    async def test_get_weather_whitespace_city(self) -> None:
        """Test error handling for whitespace-only city."""
        with pytest.raises(ValueError, match="City name cannot be empty"):
            await self.service.get_weather("   ", "US")
    
    @pytest.mark.asyncio
    async def test_get_weather_invalid_country(self) -> None:
        """Test error handling for invalid country code."""
        with pytest.raises(ValueError, match="Country code must be 2 characters"):
            await self.service.get_weather("Paris", "FRANCE")
    
    @pytest.mark.asyncio
    async def test_get_weather_empty_country(self) -> None:
        """Test error handling for empty country code."""
        with pytest.raises(ValueError, match="Country code must be 2 characters"):
            await self.service.get_weather("Paris", "")
    
    @pytest.mark.asyncio
    async def test_health_check(self) -> None:
        """Test health check functionality."""
        result = await self.service.health_check()
        
        assert isinstance(result, bool)
        assert result is True  # Should always be healthy in mock implementation
    
    @pytest.mark.asyncio
    async def test_temperature_ranges(self) -> None:
        """Test that temperature ranges are realistic for different countries."""
        # Test a few different countries
        countries = ["US", "GB", "CA", "AU"]
        
        for country in countries:
            result = await self.service.get_weather("TestCity", country)
            
            # Temperature should be within reasonable bounds
            assert -50 <= result.temperature <= 60
            assert result.country == country
    
    @pytest.mark.asyncio
    async def test_consistent_random_seed(self) -> None:
        """Test that the service produces consistent results with seeded random."""
        # Get weather for the same city multiple times
        result1 = await self.service.get_weather("TestCity", "US")
        result2 = await self.service.get_weather("TestCity", "US")
        
        # Results should be the same due to seeded random
        assert result1.temperature == result2.temperature
        assert result1.humidity == result2.humidity
        assert result1.wind_speed == result2.wind_speed
        assert result1.description == result2.description
