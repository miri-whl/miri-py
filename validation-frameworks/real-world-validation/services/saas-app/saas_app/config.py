"""Configuration management for the SAAS App.

This module handles application configuration using Pydantic Settings
for type safety and environment variable management.
"""

from typing import Optional

from pydantic import Field
from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    """Application settings with environment variable support."""
    
    # Application
    app_name: str = Field(default="SAAS App Service", description="Application name")
    version: str = Field(default="1.0.0", description="Application version")
    environment: str = Field(default="development", description="Environment (development/production)")
    debug: bool = Field(default=False, description="Debug mode")
    
    # API
    api_prefix: str = Field(default="/api/v1", description="API prefix path")
    docs_url: Optional[str] = Field(default="/docs", description="API documentation URL")
    redoc_url: Optional[str] = Field(default="/redoc", description="ReDoc documentation URL")
    
    # Database
    database_url: str = Field(
        default="sqlite:///./saas_app.db",
        description="Database connection URL"
    )
    database_echo: bool = Field(default=False, description="Enable SQL query logging")
    
    # JWT Authentication
    secret_key: str = Field(
        default="your-secret-key-change-in-production",
        description="Secret key for JWT token generation"
    )
    algorithm: str = Field(default="HS256", description="JWT algorithm")
    access_token_expire_minutes: int = Field(
        default=30,
        description="Access token expiration time in minutes"
    )
    refresh_token_expire_days: int = Field(
        default=7,
        description="Refresh token expiration time in days"
    )
    
    # Security
    password_min_length: int = Field(default=8, description="Minimum password length")
    bcrypt_rounds: int = Field(default=12, description="Bcrypt hashing rounds")
    
    # CORS
    cors_origins: list[str] = Field(
        default=["http://localhost:3000", "http://localhost:8080"],
        description="Allowed CORS origins"
    )
    
    # Rate Limiting
    rate_limit_requests: int = Field(default=100, description="Rate limit requests per window")
    rate_limit_window: int = Field(default=3600, description="Rate limit window in seconds")
    
    # Pagination
    default_page_size: int = Field(default=20, description="Default page size for lists")
    max_page_size: int = Field(default=100, description="Maximum page size for lists")
    
    class Config:
        """Pydantic configuration."""
        env_file = ".env"
        env_file_encoding = "utf-8"
        case_sensitive = False
        extra = "ignore"


# Global settings instance
settings = Settings()
