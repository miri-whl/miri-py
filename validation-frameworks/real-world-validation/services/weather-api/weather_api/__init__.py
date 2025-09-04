"""Weather API Service.

A simple FastAPI weather service for MIRI validation testing.
This package demonstrates clean API design with proper type safety,
documentation, and modern Python practices.
"""

__version__ = "1.0.0"
__author__ = "MIRI Validation Team"
__email__ = "test@example.com"

# Public API exports
from .models import WeatherResponse, HealthResponse
from .main import app

__all__ = [
    "WeatherResponse",
    "HealthResponse", 
    "app",
]
