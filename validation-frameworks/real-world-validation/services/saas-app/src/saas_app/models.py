"""Data models for the Task Management SAAS application.

This module defines all Pydantic models used throughout the application
for request/response validation, database interactions, and API documentation.
"""

from datetime import datetime
from enum import Enum
from typing import List, Optional

from pydantic import BaseModel, EmailStr, Field


class UserRole(str, Enum):
    """User roles in the system.

    Attributes:
        ADMIN: Full system access
        MANAGER: Can manage projects and users
        USER: Basic user with task access
    """

    ADMIN = "admin"
    MANAGER = "manager"
    USER = "user"


class TaskStatus(str, Enum):
    """Task status options.

    Attributes:
        TODO: Task not started
        IN_PROGRESS: Task currently being worked on
        REVIEW: Task completed, awaiting review
        DONE: Task completed and approved
    """

    TODO = "todo"
    IN_PROGRESS = "in_progress"
    REVIEW = "review"
    DONE = "done"


class TaskPriority(str, Enum):
    """Task priority levels.

    Attributes:
        LOW: Low priority task
        MEDIUM: Medium priority task
        HIGH: High priority task
        URGENT: Urgent task requiring immediate attention
    """

    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    URGENT = "urgent"


# Authentication Models
class UserLogin(BaseModel):
    """User login request model.

    Attributes:
        username: User's username or email
        password: User's password

    Example:
        ```python
        login = UserLogin(
            username="johndoe",
            password="securepass123"
        )
        ```
    """

    username: str = Field(
        ...,
        min_length=3,
        max_length=50,
        description="Username or email address",
        examples=["johndoe", "john@example.com"],
    )
    password: str = Field(
        ...,
        min_length=8,
        max_length=100,
        description="User password",
        examples=["securepass123"],
    )


class UserCreate(BaseModel):
    """User registration request model.

    Attributes:
        username: Unique username
        email: User's email address
        password: User's password
        full_name: User's full name
        role: User role (defaults to USER)

    Example:
        ```python
        user = UserCreate(
            username="johndoe",
            email="john@example.com",
            password="securepass123",
            full_name="John Doe",
            role=UserRole.USER
        )
        ```
    """

    username: str = Field(
        ...,
        min_length=3,
        max_length=50,
        description="Unique username",
        examples=["johndoe", "jane_smith", "admin"],
    )
    email: EmailStr = Field(
        ...,
        description="User's email address",
        examples=["john@example.com", "jane@company.com"],
    )
    password: str = Field(
        ...,
        min_length=8,
        max_length=100,
        description="User password (min 8 characters)",
        examples=["securepass123", "MyStr0ngP@ssw0rd"],
    )
    full_name: str = Field(
        ...,
        min_length=2,
        max_length=100,
        description="User's full name",
        examples=["John Doe", "Jane Smith", "Alice Johnson"],
    )
    role: UserRole = Field(
        default=UserRole.USER,
        description="User role in the system",
        examples=[UserRole.USER, UserRole.MANAGER, UserRole.ADMIN],
    )


class UserResponse(BaseModel):
    """User response model (public information).

    Attributes:
        id: User's unique identifier
        username: User's username
        email: User's email address
        full_name: User's full name
        role: User's role
        is_active: Whether user account is active
        created_at: Account creation timestamp

    Example:
        ```python
        user = UserResponse(
            id=1,
            username="johndoe",
            email="john@example.com",
            full_name="John Doe",
            role=UserRole.USER,
            is_active=True,
            created_at=datetime.now()
        )
        ```
    """

    id: int = Field(..., description="User's unique identifier", examples=[1, 42, 123])
    username: str = Field(
        ..., description="User's username", examples=["johndoe", "jane_smith"]
    )
    email: EmailStr = Field(
        ...,
        description="User's email address",
        examples=["john@example.com", "jane@company.com"],
    )
    full_name: str = Field(
        ..., description="User's full name", examples=["John Doe", "Jane Smith"]
    )
    role: UserRole = Field(
        ..., description="User's role", examples=[UserRole.USER, UserRole.MANAGER]
    )
    is_active: bool = Field(
        ..., description="Whether user account is active", examples=[True, False]
    )
    created_at: datetime = Field(..., description="Account creation timestamp")


class Token(BaseModel):
    """Authentication token response.

    Attributes:
        access_token: JWT access token
        token_type: Token type (always "bearer")
        expires_in: Token expiration time in seconds

    Example:
        ```python
        token = Token(
            access_token="eyJ0eXAiOiJKV1QiLCJhbGc...",
            token_type="bearer",
            expires_in=3600
        )
        ```
    """

    access_token: str = Field(
        ...,
        description="JWT access token",
        examples=["eyJ0eXAiOiJKV1QiLCJhbGciOiJIUzI1NiJ9..."],
    )
    token_type: str = Field(
        default="bearer", description="Token type", examples=["bearer"]
    )
    expires_in: int = Field(
        default=3600,
        description="Token expiration time in seconds",
        examples=[3600, 7200, 86400],
    )


# Project Models
class ProjectCreate(BaseModel):
    """Project creation request model.

    Attributes:
        name: Project name
        description: Project description

    Example:
        ```python
        project = ProjectCreate(
            name="Website Redesign",
            description="Complete redesign of company website"
        )
        ```
    """

    name: str = Field(
        ...,
        min_length=3,
        max_length=100,
        description="Project name",
        examples=["Website Redesign", "Mobile App", "API Integration"],
    )
    description: Optional[str] = Field(
        None,
        max_length=500,
        description="Project description",
        examples=[
            "Complete redesign of company website",
            "Development of new mobile application",
            "Integration with third-party API services",
        ],
    )


class ProjectUpdate(BaseModel):
    """Project update request model.

    Attributes:
        name: Updated project name
        description: Updated project description

    Example:
        ```python
        update = ProjectUpdate(
            name="Website Redesign v2",
            description="Updated scope for website redesign project"
        )
        ```
    """

    name: Optional[str] = Field(
        None,
        min_length=3,
        max_length=100,
        description="Updated project name",
        examples=["Website Redesign v2", "Mobile App Enhanced"],
    )
    description: Optional[str] = Field(
        None,
        max_length=500,
        description="Updated project description",
        examples=["Updated scope for website redesign project"],
    )


class ProjectResponse(BaseModel):
    """Project response model.

    Attributes:
        id: Project unique identifier
        name: Project name
        description: Project description
        owner_id: ID of project owner
        owner_name: Name of project owner
        created_at: Project creation timestamp
        updated_at: Last update timestamp
        task_count: Number of tasks in project

    Example:
        ```python
        project = ProjectResponse(
            id=1,
            name="Website Redesign",
            description="Complete redesign of company website",
            owner_id=42,
            owner_name="John Doe",
            created_at=datetime.now(),
            updated_at=datetime.now(),
            task_count=5
        )
        ```
    """

    id: int = Field(..., description="Project unique identifier", examples=[1, 42, 123])
    name: str = Field(
        ..., description="Project name", examples=["Website Redesign", "Mobile App"]
    )
    description: Optional[str] = Field(
        None,
        description="Project description",
        examples=["Complete redesign of company website"],
    )
    owner_id: int = Field(
        ..., description="ID of project owner", examples=[42, 123, 456]
    )
    owner_name: str = Field(
        ..., description="Name of project owner", examples=["John Doe", "Jane Smith"]
    )
    created_at: datetime = Field(..., description="Project creation timestamp")
    updated_at: datetime = Field(..., description="Last update timestamp")
    task_count: int = Field(
        default=0, description="Number of tasks in project", examples=[0, 5, 23]
    )


# Task Models
class TaskCreate(BaseModel):
    """Task creation request model.

    Attributes:
        title: Task title
        description: Task description
        project_id: ID of project this task belongs to
        assignee_id: ID of user assigned to task
        priority: Task priority level
        due_date: Task due date

    Example:
        ```python
        task = TaskCreate(
            title="Design new homepage",
            description="Create wireframes and designs for new homepage",
            project_id=1,
            assignee_id=42,
            priority=TaskPriority.HIGH,
            due_date=datetime(2024, 2, 15)
        )
        ```
    """

    title: str = Field(
        ...,
        min_length=3,
        max_length=200,
        description="Task title",
        examples=[
            "Design new homepage",
            "Implement user authentication",
            "Write API documentation",
        ],
    )
    description: Optional[str] = Field(
        None,
        max_length=1000,
        description="Task description",
        examples=[
            "Create wireframes and designs for new homepage",
            "Implement JWT-based authentication system",
            "Write comprehensive API documentation with examples",
        ],
    )
    project_id: int = Field(
        ..., description="ID of project this task belongs to", examples=[1, 5, 23]
    )
    assignee_id: Optional[int] = Field(
        None, description="ID of user assigned to task", examples=[42, 123, 456]
    )
    priority: TaskPriority = Field(
        default=TaskPriority.MEDIUM,
        description="Task priority level",
        examples=[TaskPriority.LOW, TaskPriority.HIGH, TaskPriority.URGENT],
    )
    due_date: Optional[datetime] = Field(
        None,
        description="Task due date",
        examples=["2024-02-15T23:59:59", "2024-03-01T12:00:00"],
    )


class TaskUpdate(BaseModel):
    """Task update request model.

    Attributes:
        title: Updated task title
        description: Updated task description
        assignee_id: Updated assignee ID
        status: Updated task status
        priority: Updated task priority
        due_date: Updated due date

    Example:
        ```python
        update = TaskUpdate(
            title="Design new homepage v2",
            status=TaskStatus.IN_PROGRESS,
            priority=TaskPriority.URGENT
        )
        ```
    """

    title: Optional[str] = Field(
        None,
        min_length=3,
        max_length=200,
        description="Updated task title",
        examples=["Design new homepage v2", "Implement user auth with 2FA"],
    )
    description: Optional[str] = Field(
        None,
        max_length=1000,
        description="Updated task description",
        examples=["Updated requirements for homepage design"],
    )
    assignee_id: Optional[int] = Field(
        None, description="Updated assignee ID", examples=[42, 123, 456]
    )
    status: Optional[TaskStatus] = Field(
        None,
        description="Updated task status",
        examples=[TaskStatus.TODO, TaskStatus.IN_PROGRESS, TaskStatus.DONE],
    )
    priority: Optional[TaskPriority] = Field(
        None,
        description="Updated task priority",
        examples=[TaskPriority.LOW, TaskPriority.HIGH, TaskPriority.URGENT],
    )
    due_date: Optional[datetime] = Field(
        None,
        description="Updated due date",
        examples=["2024-02-20T23:59:59", "2024-03-05T12:00:00"],
    )


class TaskResponse(BaseModel):
    """Task response model.

    Attributes:
        id: Task unique identifier
        title: Task title
        description: Task description
        project_id: ID of project this task belongs to
        project_name: Name of project this task belongs to
        assignee_id: ID of assigned user
        assignee_name: Name of assigned user
        creator_id: ID of user who created the task
        creator_name: Name of user who created the task
        status: Current task status
        priority: Task priority level
        created_at: Task creation timestamp
        updated_at: Last update timestamp
        due_date: Task due date

    Example:
        ```python
        task = TaskResponse(
            id=1,
            title="Design new homepage",
            description="Create wireframes and designs for new homepage",
            project_id=1,
            project_name="Website Redesign",
            assignee_id=42,
            assignee_name="John Doe",
            creator_id=123,
            creator_name="Jane Smith",
            status=TaskStatus.IN_PROGRESS,
            priority=TaskPriority.HIGH,
            created_at=datetime.now(),
            updated_at=datetime.now(),
            due_date=datetime(2024, 2, 15)
        )
        ```
    """

    id: int = Field(..., description="Task unique identifier", examples=[1, 42, 123])
    title: str = Field(
        ...,
        description="Task title",
        examples=["Design new homepage", "Implement user authentication"],
    )
    description: Optional[str] = Field(
        None,
        description="Task description",
        examples=["Create wireframes and designs for new homepage"],
    )
    project_id: int = Field(
        ..., description="ID of project this task belongs to", examples=[1, 5, 23]
    )
    project_name: str = Field(
        ...,
        description="Name of project this task belongs to",
        examples=["Website Redesign", "Mobile App"],
    )
    assignee_id: Optional[int] = Field(
        None, description="ID of assigned user", examples=[42, 123, 456]
    )
    assignee_name: Optional[str] = Field(
        None, description="Name of assigned user", examples=["John Doe", "Jane Smith"]
    )
    creator_id: int = Field(
        ..., description="ID of user who created the task", examples=[123, 456, 789]
    )
    creator_name: str = Field(
        ...,
        description="Name of user who created the task",
        examples=["Jane Smith", "Bob Johnson"],
    )
    status: TaskStatus = Field(
        ...,
        description="Current task status",
        examples=[TaskStatus.TODO, TaskStatus.IN_PROGRESS, TaskStatus.DONE],
    )
    priority: TaskPriority = Field(
        ...,
        description="Task priority level",
        examples=[TaskPriority.LOW, TaskPriority.HIGH, TaskPriority.URGENT],
    )
    created_at: datetime = Field(..., description="Task creation timestamp")
    updated_at: datetime = Field(..., description="Last update timestamp")
    due_date: Optional[datetime] = Field(
        None,
        description="Task due date",
        examples=["2024-02-15T23:59:59", "2024-03-01T12:00:00"],
    )


# Error Response Models
class ErrorResponse(BaseModel):
    """Standard error response model.

    Attributes:
        error: Error type code
        message: Human-readable error message
        details: Additional error context

    Example:
        ```python
        error = ErrorResponse(
            error="AUTHENTICATION_FAILED",
            message="Invalid username or password",
            details={"username": "johndoe"}
        )
        ```
    """

    error: str = Field(
        ...,
        description="Error type code",
        examples=["AUTHENTICATION_FAILED", "PROJECT_NOT_FOUND", "PERMISSION_DENIED"],
    )
    message: str = Field(
        ...,
        description="Human-readable error message",
        examples=[
            "Invalid username or password",
            "Project not found",
            "Insufficient permissions to perform this action",
        ],
    )
    details: Optional[dict] = Field(None, description="Additional error context")
