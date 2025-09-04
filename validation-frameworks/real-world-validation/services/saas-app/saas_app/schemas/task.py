"""Task-related Pydantic schemas."""

from datetime import datetime
from typing import Optional
from enum import StrEnum

from pydantic import BaseModel, Field, ConfigDict


class TaskStatus(StrEnum):
    """Task status enumeration."""
    TODO = "todo"
    IN_PROGRESS = "in_progress"
    REVIEW = "review"
    COMPLETED = "completed"
    CANCELLED = "cancelled"


class TaskPriority(StrEnum):
    """Task priority enumeration."""
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    URGENT = "urgent"


class TaskBase(BaseModel):
    """Base task schema with common fields."""
    title: str = Field(..., description="Task title", min_length=1, max_length=200)
    description: Optional[str] = Field(None, description="Task description", max_length=2000)
    status: TaskStatus = Field(default=TaskStatus.TODO, description="Task status")
    priority: TaskPriority = Field(default=TaskPriority.MEDIUM, description="Task priority")
    due_date: Optional[datetime] = Field(None, description="Task due date")
    estimated_hours: Optional[float] = Field(None, description="Estimated hours to complete", ge=0, le=999)
    actual_hours: Optional[float] = Field(None, description="Actual hours spent", ge=0, le=999)


class TaskCreate(TaskBase):
    """Schema for creating a new task."""
    project_id: int = Field(..., description="Project ID this task belongs to")
    assignee_id: Optional[int] = Field(None, description="User ID of task assignee")
    
    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "title": "Design homepage mockup",
                "description": "Create wireframes and visual design for the new homepage",
                "status": "todo",
                "priority": "high",
                "project_id": 1,
                "assignee_id": 456,
                "due_date": "2024-02-15T17:00:00Z",
                "estimated_hours": 16.0
            }
        }
    )


class TaskUpdate(BaseModel):
    """Schema for updating task information."""
    title: Optional[str] = Field(None, description="Updated task title", min_length=1, max_length=200)
    description: Optional[str] = Field(None, description="Updated task description", max_length=2000)
    status: Optional[TaskStatus] = Field(None, description="Updated task status")
    priority: Optional[TaskPriority] = Field(None, description="Updated task priority")
    assignee_id: Optional[int] = Field(None, description="Updated assignee user ID")
    due_date: Optional[datetime] = Field(None, description="Updated task due date")
    estimated_hours: Optional[float] = Field(None, description="Updated estimated hours", ge=0, le=999)
    actual_hours: Optional[float] = Field(None, description="Updated actual hours", ge=0, le=999)
    
    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "status": "in_progress",
                "actual_hours": 8.5
            }
        }
    )


class TaskResponse(TaskBase):
    """Schema for task response data."""
    id: int = Field(..., description="Task ID")
    project_id: int = Field(..., description="Project ID this task belongs to")
    assignee_id: Optional[int] = Field(None, description="User ID of task assignee")
    creator_id: int = Field(..., description="User ID of task creator")
    created_at: datetime = Field(..., description="Task creation timestamp")
    updated_at: Optional[datetime] = Field(None, description="Last update timestamp")
    completed_at: Optional[datetime] = Field(None, description="Task completion timestamp")
    
    # Computed fields
    is_overdue: bool = Field(default=False, description="Whether task is overdue")
    days_remaining: Optional[int] = Field(None, description="Days remaining until due date")
    
    model_config = ConfigDict(
        from_attributes=True,
        json_schema_extra={
            "example": {
                "id": 1,
                "title": "Design homepage mockup",
                "description": "Create wireframes and visual design for the new homepage",
                "status": "in_progress",
                "priority": "high",
                "project_id": 1,
                "assignee_id": 456,
                "creator_id": 123,
                "due_date": "2024-02-15T17:00:00Z",
                "estimated_hours": 16.0,
                "actual_hours": 8.5,
                "created_at": "2024-01-31T10:30:00Z",
                "updated_at": "2024-02-05T14:20:00Z",
                "completed_at": None,
                "is_overdue": False,
                "days_remaining": 5
            }
        }
    )


class TaskListResponse(BaseModel):
    """Schema for paginated task list response."""
    tasks: list[TaskResponse] = Field(..., description="List of tasks")
    total: int = Field(..., description="Total number of tasks")
    page: int = Field(..., description="Current page number")
    size: int = Field(..., description="Page size")
    pages: int = Field(..., description="Total number of pages")
    
    # Summary statistics
    status_counts: dict[str, int] = Field(default_factory=dict, description="Task counts by status")
    priority_counts: dict[str, int] = Field(default_factory=dict, description="Task counts by priority")
    
    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "tasks": [
                    {
                        "id": 1,
                        "title": "Design homepage mockup",
                        "description": "Create wireframes and visual design",
                        "status": "in_progress",
                        "priority": "high",
                        "project_id": 1,
                        "assignee_id": 456,
                        "creator_id": 123,
                        "due_date": "2024-02-15T17:00:00Z",
                        "estimated_hours": 16.0,
                        "actual_hours": 8.5,
                        "created_at": "2024-01-31T10:30:00Z",
                        "updated_at": "2024-02-05T14:20:00Z",
                        "completed_at": None,
                        "is_overdue": False,
                        "days_remaining": 5
                    }
                ],
                "total": 42,
                "page": 1,
                "size": 20,
                "pages": 3,
                "status_counts": {
                    "todo": 15,
                    "in_progress": 8,
                    "review": 4,
                    "completed": 12,
                    "cancelled": 3
                },
                "priority_counts": {
                    "low": 10,
                    "medium": 20,
                    "high": 8,
                    "urgent": 4
                }
            }
        }
    )
