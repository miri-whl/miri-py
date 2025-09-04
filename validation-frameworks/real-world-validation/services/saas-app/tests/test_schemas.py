"""Tests for Pydantic schemas."""

import pytest
from datetime import datetime, UTC
from pydantic import ValidationError

from saas_app.schemas.user import UserCreate, UserResponse, UserRole
from saas_app.schemas.auth import LoginRequest, Token, TokenData
from saas_app.schemas.project import ProjectCreate, ProjectStatus, ProjectPriority
from saas_app.schemas.task import TaskCreate, TaskStatus, TaskPriority


class TestUserSchemas:
    """Test user-related schemas."""
    
    def test_user_create_valid(self) -> None:
        """Test valid user creation data."""
        user_data = {
            "email": "test@example.com",
            "full_name": "Test User",
            "password": "password123",
            "role": "user"
        }
        user = UserCreate(**user_data)
        
        assert user.email == "test@example.com"
        assert user.full_name == "Test User"
        assert user.password == "password123"
        assert user.role == UserRole.USER
        assert user.is_active is True
    
    def test_user_create_invalid_email(self) -> None:
        """Test user creation with invalid email."""
        user_data = {
            "email": "invalid-email",
            "full_name": "Test User", 
            "password": "password123"
        }
        
        with pytest.raises(ValidationError):
            UserCreate(**user_data)
    
    def test_user_create_short_password(self) -> None:
        """Test user creation with short password."""
        user_data = {
            "email": "test@example.com",
            "full_name": "Test User",
            "password": "short"
        }
        
        with pytest.raises(ValidationError):
            UserCreate(**user_data)
    
    def test_user_response_from_dict(self) -> None:
        """Test user response schema creation."""
        user_data = {
            "id": 1,
            "email": "test@example.com",
            "full_name": "Test User",
            "role": "user",
            "is_active": True,
            "created_at": datetime.now(UTC),
            "updated_at": datetime.now(UTC)
        }
        
        user = UserResponse(**user_data)
        assert user.id == 1
        assert user.email == "test@example.com"


class TestAuthSchemas:
    """Test authentication-related schemas."""
    
    def test_login_request_valid(self) -> None:
        """Test valid login request."""
        login_data = {
            "email": "test@example.com",
            "password": "password123"
        }
        
        login = LoginRequest(**login_data)
        assert login.email == "test@example.com"
        assert login.password == "password123"
    
    def test_token_response(self) -> None:
        """Test token response schema."""
        token_data = {
            "access_token": "access_token_here",
            "refresh_token": "refresh_token_here",
            "expires_in": 1800
        }
        
        token = Token(**token_data)
        assert token.access_token == "access_token_here"
        assert token.refresh_token == "refresh_token_here"
        assert token.token_type == "bearer"
        assert token.expires_in == 1800
    
    def test_token_data(self) -> None:
        """Test token data schema."""
        now = datetime.now(UTC)
        token_data = {
            "sub": "123",
            "email": "test@example.com",
            "role": "user",
            "exp": now,
            "iat": now,
            "token_type": "access"
        }
        
        token = TokenData(**token_data)
        assert token.sub == "123"
        assert token.email == "test@example.com"
        assert token.token_type == "access"


class TestProjectSchemas:
    """Test project-related schemas."""
    
    def test_project_create_valid(self) -> None:
        """Test valid project creation."""
        project_data = {
            "name": "Test Project",
            "description": "A test project",
            "status": "active",
            "priority": "high"
        }
        
        project = ProjectCreate(**project_data)
        assert project.name == "Test Project"
        assert project.description == "A test project"
        assert project.status == ProjectStatus.ACTIVE
        assert project.priority == ProjectPriority.HIGH
    
    def test_project_create_minimal(self) -> None:
        """Test project creation with minimal data."""
        project_data = {"name": "Minimal Project"}
        
        project = ProjectCreate(**project_data)
        assert project.name == "Minimal Project"
        assert project.status == ProjectStatus.ACTIVE
        assert project.priority == ProjectPriority.MEDIUM
    
    def test_project_create_empty_name(self) -> None:
        """Test project creation with empty name."""
        project_data = {"name": ""}
        
        with pytest.raises(ValidationError):
            ProjectCreate(**project_data)


class TestTaskSchemas:
    """Test task-related schemas."""
    
    def test_task_create_valid(self) -> None:
        """Test valid task creation."""
        task_data = {
            "title": "Test Task",
            "description": "A test task",
            "project_id": 1,
            "status": "todo",
            "priority": "medium",
            "estimated_hours": 8.0
        }
        
        task = TaskCreate(**task_data)
        assert task.title == "Test Task"
        assert task.description == "A test task"
        assert task.project_id == 1
        assert task.status == TaskStatus.TODO
        assert task.priority == TaskPriority.MEDIUM
        assert task.estimated_hours == 8.0
    
    def test_task_create_minimal(self) -> None:
        """Test task creation with minimal data."""
        task_data = {
            "title": "Minimal Task",
            "project_id": 1
        }
        
        task = TaskCreate(**task_data)
        assert task.title == "Minimal Task"
        assert task.project_id == 1
        assert task.status == TaskStatus.TODO
        assert task.priority == TaskPriority.MEDIUM
    
    def test_task_create_invalid_hours(self) -> None:
        """Test task creation with invalid estimated hours."""
        task_data = {
            "title": "Test Task",
            "project_id": 1,
            "estimated_hours": -5.0  # Negative hours
        }
        
        with pytest.raises(ValidationError):
            TaskCreate(**task_data)
