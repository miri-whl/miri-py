"""SAAS App Service.

A comprehensive FastAPI SAAS application for MIRI validation testing.
This package demonstrates enterprise-grade patterns including JWT authentication,
CRUD operations, user management, and project tracking.
"""

__version__ = "1.0.0"
__author__ = "MIRI Validation Team"
__email__ = "test@example.com"

# Public API exports
from .main import app

__all__ = [
    "app",
]
