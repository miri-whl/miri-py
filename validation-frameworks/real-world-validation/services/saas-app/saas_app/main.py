"""Main FastAPI application for the SAAS App service.

This module defines the FastAPI application, middleware, and startup configuration.
It serves as the entry point for the SAAS application.
"""

from datetime import datetime, UTC
from typing import Dict, Any

import uvicorn
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from .config import settings

# Application metadata
app = FastAPI(
    title=settings.app_name,
    description="A comprehensive SAAS application for MIRI validation testing",
    version=settings.version,
    contact={
        "name": "MIRI Validation Team",
        "email": "test@example.com",
    },
    license_info={
        "name": "MIT",
        "url": "https://opensource.org/licenses/MIT",
    },
    docs_url=settings.docs_url,
    redoc_url=settings.redoc_url,
    debug=settings.debug,
)

# Add CORS middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.exception_handler(HTTPException)
async def http_exception_handler(request, exc: HTTPException) -> JSONResponse:
    """Custom HTTP exception handler."""
    return JSONResponse(
        status_code=exc.status_code,
        content={
            "error": {
                "code": exc.status_code,
                "message": exc.detail,
                "timestamp": datetime.now(UTC).isoformat(),
            }
        },
    )


@app.get("/health", tags=["Health"])
async def health_check() -> Dict[str, Any]:
    """Health check endpoint.
    
    Returns the current health status of the service.
    
    Returns:
        Dict containing health status and system information
    """
    return {
        "status": "healthy",
        "timestamp": datetime.now(UTC).isoformat(),
        "version": settings.version,
        "environment": settings.environment,
        "service": "SAAS App Service",
    }


@app.get("/", tags=["Root"])
async def root() -> Dict[str, Any]:
    """Root endpoint with basic service information.
    
    Returns:
        Basic service information and available endpoints
    """
    return {
        "message": f"Welcome to {settings.app_name}",
        "version": settings.version,
        "environment": settings.environment,
        "documentation": {
            "swagger": "/docs",
            "redoc": "/redoc",
        },
        "endpoints": {
            "health": "/health",
            "api": settings.api_prefix,
        },
        "features": [
            "JWT Authentication",
            "User Management", 
            "Project Management",
            "Task Management",
            "Role-Based Access Control",
        ],
    }


def start_server() -> None:
    """Start the SAAS app server.
    
    This is the entry point called by the poetry script.
    """
    uvicorn.run(
        "saas_app.main:app",
        host="0.0.0.0",
        port=8001,  # Different port from weather API
        reload=settings.debug,
        access_log=True,
        log_level="debug" if settings.debug else "info",
    )


if __name__ == "__main__":
    # Allow running directly with python -m saas_app.main
    start_server()
