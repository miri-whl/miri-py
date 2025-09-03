"""Main application entry point.

This module provides the main entry point for running the Weather API
application with uvicorn.
"""

import uvicorn

from .api import app


def main() -> None:
    """Main entry point for the Weather API application.

    Runs the FastAPI application using uvicorn with production-ready settings.

    Example:
        ```bash
        # Run directly
        python -m weather_api.main

        # Or using the console script
        weather-api
        ```
    """
    uvicorn.run(
        "weather_api.api:app", host="0.0.0.0", port=8000, reload=True, log_level="info"
    )


if __name__ == "__main__":
    main()
