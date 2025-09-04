# SAAS App Service

A comprehensive FastAPI SAAS application for MIRI validation testing. This service demonstrates enterprise-grade patterns including JWT authentication, CRUD operations, user management, and project tracking.

## Features

### 🔐 **Authentication & Security**
- **JWT Token Authentication**: Secure user sessions with access/refresh tokens
- **Password Hashing**: Bcrypt encryption for secure password storage
- **Role-Based Access**: User roles and permissions system
- **API Key Authentication**: Alternative authentication for service integrations

### 📊 **Core Functionality**
- **User Management**: Registration, login, profile management
- **Project Management**: Create, update, delete, and organize projects
- **Task Management**: Full CRUD operations for tasks within projects
- **Team Collaboration**: Multi-user project access and management

### 🏗️ **Technical Excellence**
- **SQLAlchemy ORM**: Database abstraction with PostgreSQL support
- **Database Migrations**: Alembic for schema versioning
- **Type Safety**: Comprehensive Pydantic models and FastAPI integration
- **Async/Await**: Modern Python async patterns throughout
- **Comprehensive Testing**: Unit and integration tests with pytest
- **API Documentation**: Auto-generated OpenAPI documentation

## API Endpoints

### Authentication
- `POST /auth/register` - User registration
- `POST /auth/login` - User login (returns JWT tokens)
- `POST /auth/refresh` - Refresh access token
- `POST /auth/logout` - User logout

### User Management
- `GET /users/me` - Get current user profile
- `PUT /users/me` - Update user profile
- `DELETE /users/me` - Delete user account

### Project Management
- `GET /projects` - List user's projects
- `POST /projects` - Create new project
- `GET /projects/{id}` - Get project details
- `PUT /projects/{id}` - Update project
- `DELETE /projects/{id}` - Delete project

### Task Management
- `GET /projects/{id}/tasks` - List project tasks
- `POST /projects/{id}/tasks` - Create task
- `GET /tasks/{id}` - Get task details
- `PUT /tasks/{id}` - Update task
- `DELETE /tasks/{id}` - Delete task

### Health & Monitoring
- `GET /health` - Application health check
- `GET /health/db` - Database connectivity check
- `GET /metrics` - Application metrics

## Installation & Setup

### Local Development

```bash
# Install dependencies
poetry install

# Set up environment
cp .env.example .env
# Edit .env with your database configuration

# Run database migrations
poetry run alembic upgrade head

# Start the server
poetry run saas-app

# Or run directly
poetry run uvicorn saas_app.main:app --reload
```

### Database Setup

```bash
# Install PostgreSQL (macOS)
brew install postgresql
brew services start postgresql

# Create database
createdb saas_app_dev

# Run migrations
poetry run alembic upgrade head
```

### Environment Variables

Create a `.env` file:

```env
# Database
DATABASE_URL=postgresql://username:password@localhost/saas_app_dev

# JWT
SECRET_KEY=your-secret-key-here
ALGORITHM=HS256
ACCESS_TOKEN_EXPIRE_MINUTES=30
REFRESH_TOKEN_EXPIRE_DAYS=7

# Environment
ENVIRONMENT=development
DEBUG=true
```

## Development

```bash
# Run tests
poetry run pytest

# Run with coverage
poetry run pytest --cov=saas_app

# Format code
poetry run black .
poetry run isort .

# Lint code
poetry run ruff check .
poetry run mypy .

# Database migrations
poetry run alembic revision --autogenerate -m "Description"
poetry run alembic upgrade head
```

## Building

```bash
# Build wheel
poetry build

# The wheel will be available in dist/
ls dist/saas_app_service-*.whl
```

## MIRI Validation

This service is designed to test MIRI-py validation capabilities with enterprise patterns:

1. **Complex Authentication**: JWT tokens, password hashing, role-based access
2. **Database Integration**: SQLAlchemy ORM with migrations
3. **Advanced API Design**: RESTful endpoints with proper HTTP semantics
4. **Enterprise Patterns**: Dependency injection, service layers, repository patterns
5. **Comprehensive Testing**: Unit, integration, and API tests

Use with MIRI tools:

```bash
# Build the wheel
poetry build

# Validate with MIRI
miri lint dist/saas_app_service-*.whl

# Generate MIRI metadata
miri generate ./saas_app/

# Validate MIRI compliance
miri validate ./
```

## Architecture

```
saas_app/
├── __init__.py           # Package initialization
├── main.py              # FastAPI application setup
├── config.py            # Configuration management
├── database.py          # Database connection and session management
├── models/              # SQLAlchemy database models
│   ├── __init__.py
│   ├── user.py         # User model
│   ├── project.py      # Project model
│   └── task.py         # Task model
├── schemas/             # Pydantic request/response models
│   ├── __init__.py
│   ├── auth.py         # Authentication schemas
│   ├── user.py         # User schemas
│   ├── project.py      # Project schemas
│   └── task.py         # Task schemas
├── crud/                # Database CRUD operations
│   ├── __init__.py
│   ├── user.py         # User CRUD
│   ├── project.py      # Project CRUD
│   └── task.py         # Task CRUD
├── api/                 # API route definitions
│   ├── __init__.py
│   ├── auth.py         # Authentication routes
│   ├── users.py        # User management routes
│   ├── projects.py     # Project management routes
│   └── tasks.py        # Task management routes
├── core/                # Core utilities and dependencies
│   ├── __init__.py
│   ├── auth.py         # JWT and authentication utilities
│   ├── security.py     # Password hashing and security
│   └── deps.py         # FastAPI dependencies
└── utils/               # Utility functions
    ├── __init__.py
    └── helpers.py       # General helper functions
```

## License

MIT License - see LICENSE file for details.