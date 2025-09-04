"""Tests for the main FastAPI application."""

import pytest
from fastapi.testclient import TestClient

from saas_app.main import app

client = TestClient(app)


class TestSAASApp:
    """Test suite for SAAS App main endpoints."""
    
    def test_root_endpoint(self) -> None:
        """Test the root endpoint returns service information."""
        response = client.get("/")
        assert response.status_code == 200
        
        data = response.json()
        assert "message" in data
        assert "version" in data
        assert "environment" in data
        assert "documentation" in data
        assert "endpoints" in data
        assert "features" in data
        
        # Check features list
        features = data["features"]
        assert "JWT Authentication" in features
        assert "User Management" in features
        assert "Project Management" in features
        assert "Task Management" in features
    
    def test_health_endpoint(self) -> None:
        """Test the health check endpoint."""
        response = client.get("/health")
        assert response.status_code == 200
        
        data = response.json()
        assert data["status"] == "healthy"
        assert "timestamp" in data
        assert "version" in data
        assert "environment" in data
        assert data["service"] == "SAAS App Service"
    
    def test_docs_endpoint(self) -> None:
        """Test that API documentation is available."""
        response = client.get("/docs")
        assert response.status_code == 200
    
    def test_redoc_endpoint(self) -> None:
        """Test that ReDoc documentation is available."""
        response = client.get("/redoc")
        assert response.status_code == 200
    
    def test_cors_headers(self) -> None:
        """Test that CORS headers are properly set."""
        response = client.options("/", headers={"Origin": "http://localhost:3000"})
        assert response.status_code == 200
        assert "access-control-allow-origin" in response.headers
    
    def test_404_endpoint(self) -> None:
        """Test handling of non-existent endpoints."""
        response = client.get("/nonexistent")
        assert response.status_code == 404
