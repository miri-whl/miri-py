"""Tests for the main FastAPI application."""

import pytest
from fastapi.testclient import TestClient

from weather_api.main import app

client = TestClient(app)


class TestWeatherAPI:
    """Test suite for Weather API endpoints."""
    
    def test_root_endpoint(self) -> None:
        """Test the root endpoint returns basic service info."""
        response = client.get("/")
        assert response.status_code == 200
        
        data = response.json()
        assert data["message"] == "Welcome to the Weather API Service"
        assert data["version"] == "1.0.0"
        assert "docs" in data
        assert "health" in data
        assert "weather" in data
    
    def test_health_endpoint(self) -> None:
        """Test the health check endpoint."""
        response = client.get("/health")
        assert response.status_code == 200
        
        data = response.json()
        assert data["status"] == "healthy"
        assert "timestamp" in data
    
    def test_weather_endpoint_success(self) -> None:
        """Test successful weather request."""
        response = client.get("/weather?city=London&country=GB")
        assert response.status_code == 200
        
        data = response.json()
        assert data["city"] == "London"
        assert data["country"] == "GB"
        assert isinstance(data["temperature"], float)
        assert isinstance(data["humidity"], int)
        assert isinstance(data["wind_speed"], float)
        assert "description" in data
        assert "timestamp" in data
    
    def test_weather_endpoint_default_country(self) -> None:
        """Test weather request with default country."""
        response = client.get("/weather?city=Chicago")
        assert response.status_code == 200
        
        data = response.json()
        assert data["city"] == "Chicago"
        assert data["country"] == "US"
    
    def test_weather_endpoint_missing_city(self) -> None:
        """Test weather request without city parameter."""
        response = client.get("/weather")
        assert response.status_code == 422  # Validation error
    
    def test_weather_endpoint_empty_city(self) -> None:
        """Test weather request with empty city."""
        response = client.get("/weather?city=")
        assert response.status_code == 422  # Validation error
    
    def test_weather_endpoint_invalid_country(self) -> None:
        """Test weather request with invalid country code."""
        response = client.get("/weather?city=Paris&country=FRANCE")
        assert response.status_code == 422  # Validation error
    
    def test_docs_endpoint(self) -> None:
        """Test that API documentation is available."""
        response = client.get("/docs")
        assert response.status_code == 200
    
    def test_redoc_endpoint(self) -> None:
        """Test that ReDoc documentation is available."""
        response = client.get("/redoc")
        assert response.status_code == 200
