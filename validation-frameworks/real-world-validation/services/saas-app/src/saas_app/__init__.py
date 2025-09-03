"""Task Management SAAS - Complete business application for MIRI validation testing.

This package provides a comprehensive FastAPI-based task management system
with user authentication, CRUD operations, and business logic. It demonstrates
enterprise-level API development practices and serves as a complex test case
for MIRI (Machine-Readable Interface) standard compliance tools.

Features:
    - User registration and JWT authentication
    - Role-based access control (Admin, Manager, User)
    - Complete CRUD operations for users, projects, and tasks
    - Project ownership and collaboration
    - Task assignment and status tracking
    - Rich API documentation with examples
    - Professional error handling and validation

Example:
    Basic usage of the Task Management SAAS API:

    ```python
    import httpx

    # Register a new user
    user_data = {
        "username": "johndoe",
        "email": "john@example.com",
        "password": "securepass123",
        "full_name": "John Doe"
    }
    response = httpx.post("http://localhost:8001/auth/register", json=user_data)

    # Login to get access token
    login_data = {"username": "johndoe", "password": "securepass123"}
    response = httpx.post("http://localhost:8001/auth/login", data=login_data)
    token = response.json()["access_token"]

    # Create a project
    headers = {"Authorization": f"Bearer {token}"}
    project_data = {
        "name": "My Project",
        "description": "A sample project for demonstration"
    }
    response = httpx.post("http://localhost:8001/projects/", json=project_data, headers=headers)
    ```

Architecture:
    - **Models**: Pydantic models for request/response validation
    - **Database**: SQLAlchemy ORM with async support
    - **Auth**: JWT-based authentication with role-based access
    - **API**: RESTful endpoints following OpenAPI standards
    - **Services**: Business logic layer with comprehensive error handling
"""

__version__ = "1.0.0"
__author__ = "MIRI Team"
__email__ = "team@miri.io"

from .models.auth import Token, UserCreate, UserLogin, UserResponse
from .models.projects import Project, ProjectCreate, ProjectResponse, ProjectUpdate
from .models.tasks import Task, TaskCreate, TaskResponse, TaskUpdate
from .models.users import User, UserProfile, UserUpdate
from .services.auth_service import AuthService
from .services.project_service import ProjectService
from .services.task_service import TaskService
from .services.user_service import UserService

__all__ = [
    # Auth models
    "Token",
    "UserCreate",
    "UserLogin",
    "UserResponse",
    # Project models
    "Project",
    "ProjectCreate",
    "ProjectResponse",
    "ProjectUpdate",
    # Task models
    "Task",
    "TaskCreate",
    "TaskResponse",
    "TaskUpdate",
    # User models
    "User",
    "UserProfile",
    "UserUpdate",
    # Services
    "AuthService",
    "ProjectService",
    "TaskService",
    "UserService",
]
