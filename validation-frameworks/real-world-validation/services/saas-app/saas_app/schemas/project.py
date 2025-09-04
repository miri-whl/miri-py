"""Project-related Pydantic schemas."""

from datetime import datetime
from typing import Optional
from enum import StrEnum

from pydantic import BaseModel, Field, ConfigDict


class ProjectStatus(StrEnum):
    """Project status enumeration."""
    ACTIVE = "active"
    COMPLETED = "completed" 
    ON_HOLD = "on_hold"
    ARCHIVED = "archived"


class ProjectPriority(StrEnum):
    """Project priority enumeration."""
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    URGENT = "urgent"


class ProjectBase(BaseModel):
    """Base project schema with common fields."""
    name: str = Field(..., description="Project name", min_length=1, max_length=200)
    description: Optional[str] = Field(None, description="Project description", max_length=1000)
    status: ProjectStatus = Field(default=ProjectStatus.ACTIVE, description="Project status")
    priority: ProjectPriority = Field(default=ProjectPriority.MEDIUM, description="Project priority")
    start_date: Optional[datetime] = Field(None, description="Project start date")
    end_date: Optional[datetime] = Field(None, description="Project end date")


class ProjectCreate(ProjectBase):
    """Schema for creating a new project."""
    
    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "name": "Website Redesign",
                "description": "Complete redesign of company website with modern UI/UX",
                "status": "active",
                "priority": "high",
                "start_date": "2024-02-01T00:00:00Z",
                "end_date": "2024-04-30T23:59:59Z"
            }
        }
    )


class ProjectUpdate(BaseModel):
    """Schema for updating project information."""
    name: Optional[str] = Field(None, description="Updated project name", min_length=1, max_length=200)
    description: Optional[str] = Field(None, description="Updated project description", max_length=1000)
    status: Optional[ProjectStatus] = Field(None, description="Updated project status")
    priority: Optional[ProjectPriority] = Field(None, description="Updated project priority")
    start_date: Optional[datetime] = Field(None, description="Updated project start date")
    end_date: Optional[datetime] = Field(None, description="Updated project end date")
    
    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "status": "completed",
                "end_date": "2024-03-15T23:59:59Z"
            }
        }
    )


class ProjectResponse(ProjectBase):
    """Schema for project response data."""
    id: int = Field(..., description="Project ID")
    owner_id: int = Field(..., description="Project owner user ID")
    created_at: datetime = Field(..., description="Project creation timestamp")
    updated_at: Optional[datetime] = Field(None, description="Last update timestamp")
    task_count: int = Field(default=0, description="Number of tasks in project")
    completion_percentage: float = Field(default=0.0, description="Project completion percentage")
    
    model_config = ConfigDict(
        from_attributes=True,
        json_schema_extra={
            "example": {
                "id": 1,
                "name": "Website Redesign",
                "description": "Complete redesign of company website",
                "status": "active",
                "priority": "high",
                "owner_id": 123,
                "start_date": "2024-02-01T00:00:00Z",
                "end_date": "2024-04-30T23:59:59Z",
                "created_at": "2024-01-31T10:30:00Z",
                "updated_at": "2024-01-31T12:45:00Z",
                "task_count": 15,
                "completion_percentage": 67.5
            }
        }
    )


class ProjectListResponse(BaseModel):
    """Schema for paginated project list response."""
    projects: list[ProjectResponse] = Field(..., description="List of projects")
    total: int = Field(..., description="Total number of projects")
    page: int = Field(..., description="Current page number")
    size: int = Field(..., description="Page size")
    pages: int = Field(..., description="Total number of pages")
    
    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "projects": [
                    {
                        "id": 1,
                        "name": "Website Redesign",
                        "description": "Complete redesign of company website",
                        "status": "active",
                        "priority": "high",
                        "owner_id": 123,
                        "start_date": "2024-02-01T00:00:00Z",
                        "end_date": "2024-04-30T23:59:59Z",
                        "created_at": "2024-01-31T10:30:00Z",
                        "updated_at": "2024-01-31T12:45:00Z",
                        "task_count": 15,
                        "completion_percentage": 67.5
                    }
                ],
                "total": 25,
                "page": 1,
                "size": 20,
                "pages": 2
            }
        }
    )
