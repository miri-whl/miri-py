# Task Management SAAS

Complete Task Management SAAS application for MIRI validation testing.

## Overview

This FastAPI-based application provides a comprehensive business system with user authentication, project management, and task operations. It demonstrates enterprise-level API development practices and serves as a complex test case for MIRI (Machine-Readable Interface) standard compliance tools.

## Features

- 👤 **User Management**: Registration, authentication, and role-based access control
- 🔐 **JWT Authentication**: Secure token-based authentication system
- 📊 **Project Management**: Complete CRUD operations for projects
- ✅ **Task Management**: Full task lifecycle with assignments and status tracking
- 🏢 **Business Logic**: Real-world business scenarios and workflows
- 🎯 **Role-Based Access**: Admin, Manager, and User roles with different permissions
- 📚 **Rich Documentation**: Comprehensive OpenAPI/Swagger documentation
- ✅ **Type Safety**: Full type hints and Pydantic validation

## Quick Start

### Installation

```bash
# Install with pip
pip install task-management-saas

# Or install from source
cd task-management-saas
pip install -e .
```

### Running the Service

```bash
# Using the console script
task-saas

# Or directly with Python
python -m saas_app.main

# Or with uvicorn
uvicorn saas_app.api:app --reload --port 8001
```

The API will be available at `http://localhost:8001`

### API Documentation

- **Swagger UI**: http://localhost:8001/docs
- **ReDoc**: http://localhost:8001/redoc

## API Usage Examples

### 1. User Registration

```bash
curl -X POST "http://localhost:8001/auth/register" \
     -H "Content-Type: application/json" \
     -d '{
       "username": "johndoe",
       "email": "john@example.com",
       "password": "securepass123",
       "full_name": "John Doe",
       "role": "user"
     }'
```

### 2. User Login

```bash
curl -X POST "http://localhost:8001/auth/login" \
     -H "Content-Type: application/json" \
     -d '{
       "username": "johndoe",
       "password": "securepass123"
     }'
```

Response:
```json
{
  "access_token": "mock_jwt_token_user_3_...",
  "token_type": "bearer",
  "expires_in": 3600
}
```

### 3. Create a Project

```bash
curl -X POST "http://localhost:8001/projects/" \
     -H "Authorization: Bearer YOUR_TOKEN" \
     -H "Content-Type: application/json" \
     -d '{
       "name": "Website Redesign",
       "description": "Complete redesign of company website"
     }'
```

### 4. Create a Task

```bash
curl -X POST "http://localhost:8001/tasks/" \
     -H "Authorization: Bearer YOUR_TOKEN" \
     -H "Content-Type: application/json" \
     -d '{
       "title": "Design new homepage",
       "description": "Create wireframes and designs for new homepage",
       "project_id": 1,
       "priority": "high",
       "due_date": "2024-02-15T23:59:59"
     }'
```

### 5. Update Task Status

```bash
curl -X PUT "http://localhost:8001/tasks/1" \
     -H "Authorization: Bearer YOUR_TOKEN" \
     -H "Content-Type: application/json" \
     -d '{
       "status": "in_progress",
       "assignee_id": 2
     }'
```

## Python Client Example

```python
import httpx
import asyncio

async def demo_workflow():
    base_url = "http://localhost:8001"

    async with httpx.AsyncClient() as client:
        # Register a user
        user_data = {
            "username": "demuser",
            "email": "demo@example.com",
            "password": "demopass123",
            "full_name": "Demo User"
        }
        response = await client.post(f"{base_url}/auth/register", json=user_data)
        print("User registered:", response.json())

        # Login
        login_data = {"username": "demuser", "password": "demopass123"}
        response = await client.post(f"{base_url}/auth/login", json=login_data)
        token = response.json()["access_token"]

        # Set authorization header
        headers = {"Authorization": f"Bearer {token}"}

        # Create a project
        project_data = {
            "name": "Demo Project",
            "description": "A demonstration project"
        }
        response = await client.post(f"{base_url}/projects/", json=project_data, headers=headers)
        project = response.json()
        print("Project created:", project)

        # Create a task
        task_data = {
            "title": "Demo Task",
            "description": "A demonstration task",
            "project_id": project["id"],
            "priority": "medium"
        }
        response = await client.post(f"{base_url}/tasks/", json=task_data, headers=headers)
        task = response.json()
        print("Task created:", task)

        # Update task status
        update_data = {"status": "in_progress"}
        response = await client.put(f"{base_url}/tasks/{task['id']}", json=update_data, headers=headers)
        updated_task = response.json()
        print("Task updated:", updated_task)

# Run the demo
asyncio.run(demo_workflow())
```

## Demo Data

The service comes with demo accounts for testing:

- **Admin**: username=`admin`, password=`admin123`
- **Manager**: username=`manager`, password=`manager123`

## API Reference

### Authentication Endpoints

- `POST /auth/register` - Register new user
- `POST /auth/login` - User login

### User Endpoints

- `GET /users/me` - Get current user info
- `GET /users/` - List users (managers only)

### Project Endpoints

- `POST /projects/` - Create project
- `GET /projects/` - List projects
- `GET /projects/{id}` - Get project details

### Task Endpoints

- `POST /tasks/` - Create task
- `GET /tasks/` - List tasks (with filtering)
- `GET /tasks/{id}` - Get task details
- `PUT /tasks/{id}` - Update task

## User Roles

### User
- Create and manage own projects
- Create and manage tasks in accessible projects
- Update tasks they created or are assigned to

### Manager
- All User permissions
- View and manage all projects
- View and manage all tasks
- View all users

### Admin
- All Manager permissions
- Full system access
- User management capabilities

## Building Distribution

### Create Wheel

```bash
# Using pip
pip wheel . --no-deps

# Using poetry (if available)
poetry build
```

### Test Installation

```bash
# Install the wheel
pip install dist/task_management_saas-1.0.0-py3-none-any.whl

# Test the service
task-saas
```

## Development

### Setup

```bash
# Clone and install in development mode
git clone <repository-url>
cd task-management-saas
pip install -e ".[dev]"
```

### Running Tests

```bash
pytest
```

### Code Quality

```bash
# Format code
black src/ tests/

# Sort imports
isort src/ tests/

# Type checking
mypy src/

# Run all checks
pre-commit run --all-files
```

## MIRI Compliance

This package demonstrates MIRI standard compliance features:

- ✅ **Rich Type Hints**: Complete type annotations throughout
- ✅ **Comprehensive Docstrings**: Detailed documentation with examples
- ✅ **Pydantic Models**: Strong data validation and serialization
- ✅ **OpenAPI Schema**: Auto-generated comprehensive API documentation
- ✅ **Professional Structure**: Standard Python package layout
- ✅ **Business Logic**: Real-world scenarios and workflows
- ✅ **Error Handling**: Structured error responses with details
- ✅ **Authentication**: JWT-based security implementation
- ✅ **Role-Based Access**: Enterprise-level permission system

## License

MIT License - see LICENSE file for details.

## Support

For issues and questions:
- GitHub Issues: [Create an issue](https://github.com/miri-standard/task-management-saas/issues)
- Email: team@miri.io
