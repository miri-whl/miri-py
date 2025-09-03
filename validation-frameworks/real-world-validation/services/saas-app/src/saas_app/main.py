"""Main application entry point for Task Management SAAS.

This module provides the main entry point and FastAPI application setup
for the Task Management SAAS system.
"""

import uvicorn

from .api import app


def main() -> None:
    """Main entry point for the Task Management SAAS application.

    Runs the FastAPI application using uvicorn with production-ready settings.

    Example:
        ```bash
        # Run directly
        python -m saas_app.main

        # Or using the console script
        task-saas
        ```
    """
    uvicorn.run(
        "saas_app.api:app", host="0.0.0.0", port=8001, reload=True, log_level="info"
    )


if __name__ == "__main__":
    main()
