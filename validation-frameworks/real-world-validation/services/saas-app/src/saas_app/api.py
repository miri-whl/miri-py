"""FastAPI application and route definitions for Task Management SAAS.

This module defines the complete FastAPI application with all endpoints
for user authentication, project management, and task operations.
"""

from datetime import datetime, timedelta
from typing import Dict, List, Optional

from fastapi import Depends, FastAPI, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from .models import (
    ErrorResponse,
    ProjectCreate,
    ProjectResponse,
    ProjectUpdate,
    TaskCreate,
    TaskResponse,
    TaskStatus,
    TaskUpdate,
    Token,
    UserCreate,
    UserLogin,
    UserResponse,
    UserRole,
)
from .service import TaskManagementService

# Create FastAPI application
app = FastAPI(
    title="Task Management SAAS",
    description="""
    Complete Task Management SAAS application for MIRI validation testing.

    This API provides comprehensive business functionality including:

    ## Features
    - **User Management**: Registration, authentication, and profile management
    - **Project Management**: Create, update, and manage projects
    - **Task Management**: Complete CRUD operations for tasks
    - **Authentication**: JWT-based authentication with role-based access
    - **Business Logic**: Real-world business scenarios and workflows

    ## Authentication
    Most endpoints require authentication via JWT Bearer token.
    Use the `/auth/login` endpoint to obtain a token after registration.

    ## Roles
    - **User**: Can create projects and tasks, manage own items
    - **Manager**: Can manage users and all projects
    - **Admin**: Full system access

    ## Workflow
    1. Register a user via `/auth/register`
    2. Login to get access token via `/auth/login`
    3. Create projects via `/projects/`
    4. Create and manage tasks via `/tasks/`
    5. Collaborate with team members
    """,
    version="1.0.0",
    contact={
        "name": "MIRI Team",
        "email": "team@miri.io",
        "url": "https://github.com/miri-standard/task-management-saas",
    },
    license_info={"name": "MIT", "url": "https://opensource.org/licenses/MIT"},
    docs_url="/docs",
    redoc_url="/redoc",
)

# Initialize service (mock implementation for MIRI testing)
service = TaskManagementService()
security = HTTPBearer()


# Dependency for authentication
async def get_current_user(
    credentials: HTTPAuthorizationCredentials = Depends(security),
) -> UserResponse:
    """Get current authenticated user from JWT token.

    Args:
        credentials: HTTP Authorization credentials

    Returns:
        Current user information

    Raises:
        HTTPException: If token is invalid or user not found
    """
    try:
        user = await service.get_user_from_token(credentials.credentials)
        if not user:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid authentication credentials",
            )
        return user
    except Exception:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid authentication credentials",
        )


# Root endpoint
@app.get("/", summary="API Information")
async def root() -> Dict[str, str]:
    """Get basic API information.

    Returns:
        Basic API information including version and documentation links.

    Example:
        ```bash
        curl http://localhost:8001/
        ```
    """
    return {
        "name": "Task Management SAAS",
        "version": "1.0.0",
        "description": "Complete Task Management SAAS application for MIRI validation testing",
        "docs": "/docs",
        "redoc": "/redoc",
    }


# Health check
@app.get("/health", summary="Health Check")
async def health_check() -> Dict[str, str]:
    """Health check endpoint.

    Returns:
        Health status of the API service.

    Example:
        ```bash
        curl http://localhost:8001/health
        ```
    """
    return {
        "status": "healthy",
        "service": "task-management-saas",
        "version": "1.0.0",
        "timestamp": datetime.now().isoformat(),
    }


# Authentication Endpoints
@app.post(
    "/auth/register",
    response_model=UserResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Register New User",
    description="Register a new user account in the system",
    responses={
        201: {"description": "User created successfully", "model": UserResponse},
        400: {
            "description": "Invalid input or user already exists",
            "model": ErrorResponse,
        },
    },
)
async def register_user(user_data: UserCreate) -> UserResponse:
    """Register a new user account.

    Creates a new user account with the provided information.
    Username and email must be unique in the system.

    Args:
        user_data: User registration information

    Returns:
        Created user information (without password)

    Raises:
        HTTPException: If username/email already exists or invalid data

    Example:
        ```bash
        curl -X POST "http://localhost:8001/auth/register" \\
             -H "Content-Type: application/json" \\
             -d '{
               "username": "johndoe",
               "email": "john@example.com",
               "password": "securepass123",
               "full_name": "John Doe",
               "role": "user"
             }'
        ```
    """
    try:
        user = await service.create_user(user_data)
        return user
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))


@app.post(
    "/auth/login",
    response_model=Token,
    summary="User Login",
    description="Authenticate user and get access token",
    responses={
        200: {"description": "Login successful", "model": Token},
        401: {"description": "Invalid credentials", "model": ErrorResponse},
    },
)
async def login_user(user_credentials: UserLogin) -> Token:
    """Authenticate user and return access token.

    Validates user credentials and returns a JWT access token
    that can be used for authenticated requests.

    Args:
        user_credentials: Username/email and password

    Returns:
        JWT access token and token information

    Raises:
        HTTPException: If credentials are invalid

    Example:
        ```bash
        curl -X POST "http://localhost:8001/auth/login" \\
             -H "Content-Type: application/json" \\
             -d '{
               "username": "johndoe",
               "password": "securepass123"
             }'
        ```
    """
    try:
        token = await service.authenticate_user(user_credentials)
        return token
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail=str(e))


# User Endpoints
@app.get(
    "/users/me",
    response_model=UserResponse,
    summary="Get Current User",
    description="Get information about the currently authenticated user",
)
async def get_current_user_info(
    current_user: UserResponse = Depends(get_current_user),
) -> UserResponse:
    """Get current user information.

    Returns information about the currently authenticated user.

    Args:
        current_user: Current authenticated user (from token)

    Returns:
        Current user information

    Example:
        ```bash
        curl -H "Authorization: Bearer YOUR_TOKEN" \\
             http://localhost:8001/users/me
        ```
    """
    return current_user


@app.get(
    "/users/",
    response_model=List[UserResponse],
    summary="List Users",
    description="Get list of all users (requires manager or admin role)",
)
async def list_users(
    skip: int = 0,
    limit: int = 100,
    current_user: UserResponse = Depends(get_current_user),
) -> List[UserResponse]:
    """Get list of users.

    Returns paginated list of users. Only accessible by managers and admins.

    Args:
        skip: Number of users to skip (for pagination)
        limit: Maximum number of users to return
        current_user: Current authenticated user

    Returns:
        List of user information

    Raises:
        HTTPException: If user doesn't have sufficient permissions

    Example:
        ```bash
        curl -H "Authorization: Bearer YOUR_TOKEN" \\
             "http://localhost:8001/users/?skip=0&limit=10"
        ```
    """
    if current_user.role not in [UserRole.MANAGER, UserRole.ADMIN]:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN, detail="Insufficient permissions"
        )

    return await service.get_users(skip=skip, limit=limit)


# Project Endpoints
@app.post(
    "/projects/",
    response_model=ProjectResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create Project",
    description="Create a new project",
)
async def create_project(
    project_data: ProjectCreate, current_user: UserResponse = Depends(get_current_user)
) -> ProjectResponse:
    """Create a new project.

    Creates a new project with the current user as the owner.

    Args:
        project_data: Project creation information
        current_user: Current authenticated user

    Returns:
        Created project information

    Example:
        ```bash
        curl -X POST "http://localhost:8001/projects/" \\
             -H "Authorization: Bearer YOUR_TOKEN" \\
             -H "Content-Type: application/json" \\
             -d '{
               "name": "Website Redesign",
               "description": "Complete redesign of company website"
             }'
        ```
    """
    return await service.create_project(project_data, current_user.id)


@app.get(
    "/projects/",
    response_model=List[ProjectResponse],
    summary="List Projects",
    description="Get list of projects accessible to current user",
)
async def list_projects(
    skip: int = 0,
    limit: int = 100,
    current_user: UserResponse = Depends(get_current_user),
) -> List[ProjectResponse]:
    """Get list of projects.

    Returns projects that the current user has access to.
    Users see their own projects, managers see all projects.

    Args:
        skip: Number of projects to skip (for pagination)
        limit: Maximum number of projects to return
        current_user: Current authenticated user

    Returns:
        List of project information

    Example:
        ```bash
        curl -H "Authorization: Bearer YOUR_TOKEN" \\
             "http://localhost:8001/projects/?skip=0&limit=10"
        ```
    """
    return await service.get_projects(current_user, skip=skip, limit=limit)


@app.get(
    "/projects/{project_id}",
    response_model=ProjectResponse,
    summary="Get Project",
    description="Get detailed information about a specific project",
)
async def get_project(
    project_id: int, current_user: UserResponse = Depends(get_current_user)
) -> ProjectResponse:
    """Get project by ID.

    Returns detailed information about a specific project.

    Args:
        project_id: ID of the project to retrieve
        current_user: Current authenticated user

    Returns:
        Project information

    Raises:
        HTTPException: If project not found or access denied

    Example:
        ```bash
        curl -H "Authorization: Bearer YOUR_TOKEN" \\
             http://localhost:8001/projects/1
        ```
    """
    project = await service.get_project(project_id, current_user)
    if not project:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Project not found"
        )
    return project


# Task Endpoints
@app.post(
    "/tasks/",
    response_model=TaskResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create Task",
    description="Create a new task",
)
async def create_task(
    task_data: TaskCreate, current_user: UserResponse = Depends(get_current_user)
) -> TaskResponse:
    """Create a new task.

    Creates a new task within a project. User must have access to the project.

    Args:
        task_data: Task creation information
        current_user: Current authenticated user

    Returns:
        Created task information

    Raises:
        HTTPException: If project not found or access denied

    Example:
        ```bash
        curl -X POST "http://localhost:8001/tasks/" \\
             -H "Authorization: Bearer YOUR_TOKEN" \\
             -H "Content-Type: application/json" \\
             -d '{
               "title": "Design new homepage",
               "description": "Create wireframes and designs",
               "project_id": 1,
               "priority": "high"
             }'
        ```
    """
    return await service.create_task(task_data, current_user)


@app.get(
    "/tasks/",
    response_model=List[TaskResponse],
    summary="List Tasks",
    description="Get list of tasks accessible to current user",
)
async def list_tasks(
    project_id: Optional[int] = None,
    status: Optional[TaskStatus] = None,
    assignee_id: Optional[int] = None,
    skip: int = 0,
    limit: int = 100,
    current_user: UserResponse = Depends(get_current_user),
) -> List[TaskResponse]:
    """Get list of tasks with optional filtering.

    Returns tasks accessible to the current user with optional filters.

    Args:
        project_id: Filter by project ID
        status: Filter by task status
        assignee_id: Filter by assignee ID
        skip: Number of tasks to skip (for pagination)
        limit: Maximum number of tasks to return
        current_user: Current authenticated user

    Returns:
        List of task information

    Example:
        ```bash
        curl -H "Authorization: Bearer YOUR_TOKEN" \\
             "http://localhost:8001/tasks/?project_id=1&status=in_progress"
        ```
    """
    return await service.get_tasks(
        current_user,
        project_id=project_id,
        status=status,
        assignee_id=assignee_id,
        skip=skip,
        limit=limit,
    )


@app.get(
    "/tasks/{task_id}",
    response_model=TaskResponse,
    summary="Get Task",
    description="Get detailed information about a specific task",
)
async def get_task(
    task_id: int, current_user: UserResponse = Depends(get_current_user)
) -> TaskResponse:
    """Get task by ID.

    Returns detailed information about a specific task.

    Args:
        task_id: ID of the task to retrieve
        current_user: Current authenticated user

    Returns:
        Task information

    Raises:
        HTTPException: If task not found or access denied

    Example:
        ```bash
        curl -H "Authorization: Bearer YOUR_TOKEN" \\
             http://localhost:8001/tasks/1
        ```
    """
    task = await service.get_task(task_id, current_user)
    if not task:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Task not found"
        )
    return task


@app.put(
    "/tasks/{task_id}",
    response_model=TaskResponse,
    summary="Update Task",
    description="Update an existing task",
)
async def update_task(
    task_id: int,
    task_update: TaskUpdate,
    current_user: UserResponse = Depends(get_current_user),
) -> TaskResponse:
    """Update an existing task.

    Updates task information. Only task creator, assignee, or managers can update tasks.

    Args:
        task_id: ID of the task to update
        task_update: Task update information
        current_user: Current authenticated user

    Returns:
        Updated task information

    Raises:
        HTTPException: If task not found or access denied

    Example:
        ```bash
        curl -X PUT "http://localhost:8001/tasks/1" \\
             -H "Authorization: Bearer YOUR_TOKEN" \\
             -H "Content-Type: application/json" \\
             -d '{
               "status": "in_progress",
               "priority": "urgent"
             }'
        ```
    """
    task = await service.update_task(task_id, task_update, current_user)
    if not task:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Task not found"
        )
    return task


# Global exception handler
@app.exception_handler(Exception)
async def global_exception_handler(request, exc: Exception):
    """Global exception handler for unhandled errors."""
    return {
        "error": "INTERNAL_SERVER_ERROR",
        "message": "An unexpected error occurred",
        "details": {"type": type(exc).__name__},
    }
