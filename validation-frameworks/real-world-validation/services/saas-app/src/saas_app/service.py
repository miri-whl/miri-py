"""Business logic service for Task Management SAAS.

This module provides the core business logic and data management
for the Task Management SAAS application. It implements a mock
data layer for MIRI validation testing purposes.
"""

import hashlib
import secrets
from datetime import datetime, timedelta
from typing import Dict, List, Optional

from .models import (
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


class TaskManagementService:
    """Core service providing business logic for task management system.

    This service implements a complete mock business layer for testing purposes.
    In a real application, this would interface with a database and external services.

    Attributes:
        users: Mock user storage
        projects: Mock project storage
        tasks: Mock task storage
        next_user_id: Counter for user IDs
        next_project_id: Counter for project IDs
        next_task_id: Counter for task IDs

    Example:
        ```python
        service = TaskManagementService()

        # Create a user
        user_data = UserCreate(
            username="johndoe",
            email="john@example.com",
            password="securepass123",
            full_name="John Doe"
        )
        user = await service.create_user(user_data)

        # Create a project
        project_data = ProjectCreate(
            name="My Project",
            description="A sample project"
        )
        project = await service.create_project(project_data, user.id)
        ```
    """

    def __init__(self) -> None:
        """Initialize the task management service with mock data."""
        self.users: Dict[int, UserResponse] = {}
        self.projects: Dict[int, ProjectResponse] = {}
        self.tasks: Dict[int, TaskResponse] = {}
        self.user_credentials: Dict[str, str] = {}  # username -> hashed_password
        self.next_user_id = 1
        self.next_project_id = 1
        self.next_task_id = 1

        # Initialize with demo data
        self._initialize_demo_data()

    def _initialize_demo_data(self) -> None:
        """Initialize service with sample data for testing."""
        # Create demo admin user
        admin_user = UserResponse(
            id=self.next_user_id,
            username="admin",
            email="admin@example.com",
            full_name="System Administrator",
            role=UserRole.ADMIN,
            is_active=True,
            created_at=datetime.now(),
        )
        self.users[self.next_user_id] = admin_user
        self.user_credentials["admin"] = self._hash_password("admin123")
        self.next_user_id += 1

        # Create demo manager user
        manager_user = UserResponse(
            id=self.next_user_id,
            username="manager",
            email="manager@example.com",
            full_name="Project Manager",
            role=UserRole.MANAGER,
            is_active=True,
            created_at=datetime.now(),
        )
        self.users[self.next_user_id] = manager_user
        self.user_credentials["manager"] = self._hash_password("manager123")
        self.next_user_id += 1

        # Create demo project
        demo_project = ProjectResponse(
            id=self.next_project_id,
            name="Demo Project",
            description="A sample project for demonstration purposes",
            owner_id=admin_user.id,
            owner_name=admin_user.full_name,
            created_at=datetime.now(),
            updated_at=datetime.now(),
            task_count=0,
        )
        self.projects[self.next_project_id] = demo_project
        self.next_project_id += 1

    def _hash_password(self, password: str) -> str:
        """Hash a password for secure storage.

        Args:
            password: Plain text password

        Returns:
            Hashed password string
        """
        return hashlib.sha256(password.encode()).hexdigest()

    def _verify_password(self, password: str, hashed: str) -> bool:
        """Verify a password against its hash.

        Args:
            password: Plain text password to verify
            hashed: Stored password hash

        Returns:
            True if password matches, False otherwise
        """
        return self._hash_password(password) == hashed

    def _generate_token(self, user_id: int) -> str:
        """Generate a JWT-style token for a user.

        Args:
            user_id: User ID to encode in token

        Returns:
            Mock JWT token string
        """
        # In a real application, this would be a proper JWT token
        return f"mock_jwt_token_user_{user_id}_{secrets.token_urlsafe(32)}"

    def _parse_token(self, token: str) -> Optional[int]:
        """Parse user ID from a token.

        Args:
            token: JWT token string

        Returns:
            User ID if token is valid, None otherwise
        """
        try:
            if token.startswith("mock_jwt_token_user_"):
                parts = token.split("_")
                if len(parts) >= 4:
                    return int(parts[3])
        except (ValueError, IndexError):
            pass
        return None

    async def create_user(self, user_data: UserCreate) -> UserResponse:
        """Create a new user account.

        Args:
            user_data: User creation information

        Returns:
            Created user information

        Raises:
            ValueError: If username or email already exists
        """
        # Check if username exists
        if user_data.username in self.user_credentials:
            raise ValueError("Username already exists")

        # Check if email exists
        for user in self.users.values():
            if user.email == user_data.email:
                raise ValueError("Email already exists")

        # Create new user
        user = UserResponse(
            id=self.next_user_id,
            username=user_data.username,
            email=user_data.email,
            full_name=user_data.full_name,
            role=user_data.role,
            is_active=True,
            created_at=datetime.now(),
        )

        self.users[self.next_user_id] = user
        self.user_credentials[user_data.username] = self._hash_password(
            user_data.password
        )
        self.next_user_id += 1

        return user

    async def authenticate_user(self, credentials: UserLogin) -> Token:
        """Authenticate a user and return access token.

        Args:
            credentials: User login credentials

        Returns:
            JWT access token

        Raises:
            ValueError: If credentials are invalid
        """
        # Check credentials
        if credentials.username not in self.user_credentials:
            raise ValueError("Invalid username or password")

        stored_hash = self.user_credentials[credentials.username]
        if not self._verify_password(credentials.password, stored_hash):
            raise ValueError("Invalid username or password")

        # Find user
        user = None
        for u in self.users.values():
            if u.username == credentials.username:
                user = u
                break

        if not user or not user.is_active:
            raise ValueError("User account is inactive")

        # Generate token
        token = self._generate_token(user.id)

        return Token(access_token=token, token_type="bearer", expires_in=3600)

    async def get_user_from_token(self, token: str) -> Optional[UserResponse]:
        """Get user information from JWT token.

        Args:
            token: JWT access token

        Returns:
            User information if token is valid, None otherwise
        """
        user_id = self._parse_token(token)
        if user_id and user_id in self.users:
            return self.users[user_id]
        return None

    async def get_users(self, skip: int = 0, limit: int = 100) -> List[UserResponse]:
        """Get list of users with pagination.

        Args:
            skip: Number of users to skip
            limit: Maximum number of users to return

        Returns:
            List of user information
        """
        users = list(self.users.values())
        return users[skip : skip + limit]

    async def create_project(
        self, project_data: ProjectCreate, owner_id: int
    ) -> ProjectResponse:
        """Create a new project.

        Args:
            project_data: Project creation information
            owner_id: ID of the project owner

        Returns:
            Created project information
        """
        owner = self.users.get(owner_id)
        if not owner:
            raise ValueError("Owner not found")

        project = ProjectResponse(
            id=self.next_project_id,
            name=project_data.name,
            description=project_data.description,
            owner_id=owner_id,
            owner_name=owner.full_name,
            created_at=datetime.now(),
            updated_at=datetime.now(),
            task_count=0,
        )

        self.projects[self.next_project_id] = project
        self.next_project_id += 1

        return project

    async def get_projects(
        self, current_user: UserResponse, skip: int = 0, limit: int = 100
    ) -> List[ProjectResponse]:
        """Get list of projects accessible to user.

        Args:
            current_user: Current authenticated user
            skip: Number of projects to skip
            limit: Maximum number of projects to return

        Returns:
            List of project information
        """
        projects = list(self.projects.values())

        # Filter projects based on user role
        if current_user.role not in [UserRole.MANAGER, UserRole.ADMIN]:
            # Regular users only see their own projects
            projects = [p for p in projects if p.owner_id == current_user.id]

        return projects[skip : skip + limit]

    async def get_project(
        self, project_id: int, current_user: UserResponse
    ) -> Optional[ProjectResponse]:
        """Get project by ID.

        Args:
            project_id: ID of the project
            current_user: Current authenticated user

        Returns:
            Project information if found and accessible, None otherwise
        """
        project = self.projects.get(project_id)
        if not project:
            return None

        # Check access permissions
        if (
            current_user.role not in [UserRole.MANAGER, UserRole.ADMIN]
            and project.owner_id != current_user.id
        ):
            return None

        return project

    async def create_task(
        self, task_data: TaskCreate, current_user: UserResponse
    ) -> TaskResponse:
        """Create a new task.

        Args:
            task_data: Task creation information
            current_user: Current authenticated user

        Returns:
            Created task information

        Raises:
            ValueError: If project not found or access denied
        """
        # Verify project access
        project = await self.get_project(task_data.project_id, current_user)
        if not project:
            raise ValueError("Project not found or access denied")

        # Get assignee info if specified
        assignee_name = None
        if task_data.assignee_id:
            assignee = self.users.get(task_data.assignee_id)
            if assignee:
                assignee_name = assignee.full_name

        task = TaskResponse(
            id=self.next_task_id,
            title=task_data.title,
            description=task_data.description,
            project_id=task_data.project_id,
            project_name=project.name,
            assignee_id=task_data.assignee_id,
            assignee_name=assignee_name,
            creator_id=current_user.id,
            creator_name=current_user.full_name,
            status=TaskStatus.TODO,
            priority=task_data.priority,
            created_at=datetime.now(),
            updated_at=datetime.now(),
            due_date=task_data.due_date,
        )

        self.tasks[self.next_task_id] = task
        self.next_task_id += 1

        # Update project task count
        project.task_count += 1
        project.updated_at = datetime.now()

        return task

    async def get_tasks(
        self,
        current_user: UserResponse,
        project_id: Optional[int] = None,
        status: Optional[TaskStatus] = None,
        assignee_id: Optional[int] = None,
        skip: int = 0,
        limit: int = 100,
    ) -> List[TaskResponse]:
        """Get list of tasks with optional filtering.

        Args:
            current_user: Current authenticated user
            project_id: Filter by project ID
            status: Filter by task status
            assignee_id: Filter by assignee ID
            skip: Number of tasks to skip
            limit: Maximum number of tasks to return

        Returns:
            List of task information
        """
        tasks = list(self.tasks.values())

        # Filter by user access
        accessible_project_ids = set()
        for project in self.projects.values():
            if (
                current_user.role in [UserRole.MANAGER, UserRole.ADMIN]
                or project.owner_id == current_user.id
            ):
                accessible_project_ids.add(project.id)

        tasks = [t for t in tasks if t.project_id in accessible_project_ids]

        # Apply filters
        if project_id:
            tasks = [t for t in tasks if t.project_id == project_id]
        if status:
            tasks = [t for t in tasks if t.status == status]
        if assignee_id:
            tasks = [t for t in tasks if t.assignee_id == assignee_id]

        return tasks[skip : skip + limit]

    async def get_task(
        self, task_id: int, current_user: UserResponse
    ) -> Optional[TaskResponse]:
        """Get task by ID.

        Args:
            task_id: ID of the task
            current_user: Current authenticated user

        Returns:
            Task information if found and accessible, None otherwise
        """
        task = self.tasks.get(task_id)
        if not task:
            return None

        # Check project access
        project = await self.get_project(task.project_id, current_user)
        if not project:
            return None

        return task

    async def update_task(
        self, task_id: int, task_update: TaskUpdate, current_user: UserResponse
    ) -> Optional[TaskResponse]:
        """Update an existing task.

        Args:
            task_id: ID of the task to update
            task_update: Task update information
            current_user: Current authenticated user

        Returns:
            Updated task information if successful, None if not found
        """
        task = await self.get_task(task_id, current_user)
        if not task:
            return None

        # Check permissions (task creator, assignee, or manager)
        can_update = (
            current_user.role in [UserRole.MANAGER, UserRole.ADMIN]
            or task.creator_id == current_user.id
            or task.assignee_id == current_user.id
        )

        if not can_update:
            return None

        # Apply updates
        if task_update.title is not None:
            task.title = task_update.title
        if task_update.description is not None:
            task.description = task_update.description
        if task_update.status is not None:
            task.status = task_update.status
        if task_update.priority is not None:
            task.priority = task_update.priority
        if task_update.due_date is not None:
            task.due_date = task_update.due_date
        if task_update.assignee_id is not None:
            task.assignee_id = task_update.assignee_id
            # Update assignee name
            if task_update.assignee_id:
                assignee = self.users.get(task_update.assignee_id)
                task.assignee_name = assignee.full_name if assignee else None
            else:
                task.assignee_name = None

        task.updated_at = datetime.now()

        return task
