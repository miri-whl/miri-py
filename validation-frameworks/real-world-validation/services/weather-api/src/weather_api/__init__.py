"""Weather API - Simple weather service for MIRI validation testing.

This package provides a FastAPI-based weather service that demonstrates
best practices for API development and serves as a test case for the
MIRI (Machine-Readable Interface) standard compliance tools.

Example:
    Basic usage of the Weather API:

    ```python
    import httpx

    # Get weather for a city
    response = httpx.get("http://localhost:8000/weather/current?city=London&country=UK")
    weather_data = response.json()
    print(f"Temperature: {weather_data['temperature']}°C")
    ```

Note:
    This API requires an OpenWeatherMap API key to be set in the environment
    variable OPENWEATHERMAP_API_KEY for full functionality.
"""

__version__ = "1.0.0"
__author__ = "MIRI Team"
__email__ = "team@miri.io"

from .models import WeatherData, WeatherRequest, WeatherResponse
from .service import WeatherService

__all__ = [
    "WeatherData",
    "WeatherRequest",
    "WeatherResponse",
    "WeatherService",
]
