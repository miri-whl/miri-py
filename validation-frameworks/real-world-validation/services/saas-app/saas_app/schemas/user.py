"""User-related Pydantic schemas."""

from datetime import datetime
from typing import Optional
from enum import StrEnum

from pydantic import BaseModel, Field, EmailStr, ConfigDict


class UserRole(StrEnum):
    """User role enumeration."""
    ADMIN = "admin"
    USER = "user"
    MANAGER = "manager"


class UserBase(BaseModel):
    """Base user schema with common fields."""
    email: EmailStr = Field(..., description="User email address")
    full_name: str = Field(..., description="User full name", min_length=2, max_length=100)
    is_active: bool = Field(default=True, description="Whether user account is active")
    role: UserRole = Field(default=UserRole.USER, description="User role")


class UserCreate(UserBase):
    """Schema for creating a new user."""
    password: str = Field(..., description="User password", min_length=8, max_length=128)
    
    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "email": "user@example.com",
                "full_name": "John Doe",
                "password": "securepassword123",
                "role": "user",
                "is_active": True
            }
        }
    )


class UserUpdate(BaseModel):
    """Schema for updating user information."""
    email: Optional[EmailStr] = Field(None, description="Updated email address")
    full_name: Optional[str] = Field(None, description="Updated full name", min_length=2, max_length=100)
    is_active: Optional[bool] = Field(None, description="Updated active status")
    role: Optional[UserRole] = Field(None, description="Updated user role")
    
    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "full_name": "John Updated Doe",
                "is_active": True
            }
        }
    )


class UserResponse(UserBase):
    """Schema for user response data."""
    id: int = Field(..., description="User ID")
    created_at: datetime = Field(..., description="User creation timestamp")
    updated_at: Optional[datetime] = Field(None, description="Last update timestamp")
    
    model_config = ConfigDict(
        from_attributes=True,
        json_schema_extra={
            "example": {
                "id": 1,
                "email": "user@example.com",
                "full_name": "John Doe",
                "role": "user",
                "is_active": True,
                "created_at": "2024-01-31T10:30:00Z",
                "updated_at": "2024-01-31T12:45:00Z"
            }
        }
    )


class UserListResponse(BaseModel):
    """Schema for paginated user list response."""
    users: list[UserResponse] = Field(..., description="List of users")
    total: int = Field(..., description="Total number of users")
    page: int = Field(..., description="Current page number")
    size: int = Field(..., description="Page size")
    pages: int = Field(..., description="Total number of pages")
    
    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "users": [
                    {
                        "id": 1,
                        "email": "user@example.com",
                        "full_name": "John Doe",
                        "role": "user",
                        "is_active": True,
                        "created_at": "2024-01-31T10:30:00Z",
                        "updated_at": "2024-01-31T12:45:00Z"
                    }
                ],
                "total": 50,
                "page": 1,
                "size": 20,
                "pages": 3
            }
        }
    )
