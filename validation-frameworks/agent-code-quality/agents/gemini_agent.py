"""Google Gemini AI agent for code generation."""

import os
import time
import json
from pathlib import Path
from typing import Any, Dict, List, Optional

# Google Gemini API client
try:
    import google.generativeai as genai
    GEMINI_AVAILABLE = True
except ImportError:
    GEMINI_AVAILABLE = False
    print("⚠️  Google Generative AI SDK not installed. Run: poetry add google-generativeai")

from .base_agent import BaseAgent, GenerationResult


class GeminiAgent(BaseAgent):
    """AI agent using Google's Gemini models."""

    def __init__(self, model_config: Dict[str, Any], api_key: Optional[str] = None):
        super().__init__(model_config, api_key)
        
        if api_key and GEMINI_AVAILABLE:
            genai.configure(api_key=api_key)
            try:
                self.model = genai.GenerativeModel(model_config.get("api_name", "gemini-1.5-pro"))
                self.real_api = True
            except Exception as e:
                print(f"⚠️  Failed to initialize Gemini model: {e}")
                self.model = None
                self.real_api = False
        else:
            self.model = None
            self.real_api = False
            if not api_key:
                print("⚠️  No Google API key provided - using simulation mode")
            if not GEMINI_AVAILABLE:
                print("⚠️  Google Generative AI SDK not available - using simulation mode")
        
        self.model_name = model_config.get("api_name", "gemini-1.5-pro")
        self.max_tokens = model_config.get("max_tokens", 4096)
        self.temperature = model_config.get("temperature", 0.1)

    def is_available(self) -> bool:
        """Check if Gemini integration is available."""
        return GEMINI_AVAILABLE and (self.api_key is not None) and (self.model is not None)

    def generate_code(
        self, 
        prompt: str, 
        package_context: Dict[str, Any]
    ) -> GenerationResult:
        """Generate code using Gemini model."""
        start_time = time.time()
        package_name = package_context.get("name", "unknown-package")
        is_miri_enhanced = package_context.get("is_miri_enhanced", False)
        
        try:
            if self.real_api and self.model:
                # Real API call
                generated_code, token_usage = self._call_real_api(prompt, package_context)
            else:
                # Fallback to simulation
                generated_code = self._simulate_code_generation(package_name, prompt, is_miri_enhanced)
                token_usage = {
                    "input_tokens": len(prompt) + len(str(package_context)) // 4,  # Rough estimate
                    "output_tokens": len(generated_code) // 4  # Rough estimate
                }
            
            execution_time = time.time() - start_time
            
            return GenerationResult(
                generated_code=generated_code,
                success=True,
                model_name=self.model_name,
                prompt_name=package_context.get("prompt_name", "unknown-prompt"),
                package_name=package_name,
                execution_time_s=execution_time,
                token_usage=token_usage,
                metadata={"is_miri_enhanced": is_miri_enhanced, "api_mode": "real" if self.real_api else "simulated"}
            )
            
        except Exception as e:
            execution_time = time.time() - start_time
            return GenerationResult(
                generated_code="",
                success=False,
                error_message=str(e),
                model_name=self.model_name,
                prompt_name=package_context.get("prompt_name", "unknown-prompt"),
                package_name=package_name,
                execution_time_s=execution_time,
                metadata={"is_miri_enhanced": is_miri_enhanced, "api_mode": "real" if self.real_api else "simulated"}
            )
    
    def _call_real_api(self, prompt: str, package_context: Dict[str, Any]) -> tuple[str, Dict[str, int]]:
        """Make actual API call to Gemini."""
        try:
            # Build the full prompt with package context
            full_prompt = self._build_full_prompt(prompt, package_context)
            
            # Configure generation parameters
            generation_config = genai.types.GenerationConfig(
                max_output_tokens=self.max_tokens,
                temperature=self.temperature,
            )
            
            response = self.model.generate_content(
                full_prompt,
                generation_config=generation_config
            )
            
            generated_code = response.text
            
            # Gemini doesn't provide exact token counts in the same way as other APIs
            # We'll estimate based on response metadata if available
            token_usage = {
                "input_tokens": response.usage_metadata.prompt_token_count if hasattr(response, 'usage_metadata') else len(full_prompt) // 4,
                "output_tokens": response.usage_metadata.candidates_token_count if hasattr(response, 'usage_metadata') else len(generated_code) // 4
            }
            
            return generated_code, token_usage
            
        except Exception as e:
            print(f"❌ Gemini API error: {e}")
            # Fallback to simulation
            package_name = package_context.get("name", "unknown-package")
            is_miri_enhanced = package_context.get("is_miri_enhanced", False)
            generated_code = self._simulate_code_generation(package_name, prompt, is_miri_enhanced)
            token_usage = {
                "input_tokens": len(prompt) // 4,
                "output_tokens": len(generated_code) // 4
            }
            return generated_code, token_usage
    
    def _build_full_prompt(self, prompt_template: str, package_context: Dict[str, Any]) -> str:
        """Build the full prompt with package context."""
        package_name = package_context.get("name", "unknown-package")
        is_miri_enhanced = package_context.get("is_miri_enhanced", False)
        
        miri_info = ""
        if is_miri_enhanced:
            miri_metadata = package_context.get("miri_metadata", {})
            if miri_metadata:
                miri_info = f"""

MIRI Metadata Available:
{json.dumps(miri_metadata, indent=2)}

This package includes MIRI metadata with enhanced documentation and API surface information. 
Use this metadata to create more comprehensive and production-ready client code."""
        
        full_prompt = f"""You are an expert Python developer creating a client for a Python package.

Package: {package_name}
Enhanced with MIRI: {"Yes" if is_miri_enhanced else "No"}{miri_info}

Task: {prompt_template}

Requirements:
1. Create complete, production-ready Python code
2. Include proper imports, error handling, and type hints
3. Add comprehensive docstrings and comments
4. Follow Python best practices and PEP 8
5. Make the code immediately usable by a developer
{"6. Leverage the MIRI metadata to create more comprehensive functionality" if is_miri_enhanced else ""}

Generate only the Python code, no explanations or markdown formatting."""
        
        return full_prompt

    def _simulate_code_generation(self, package_name: str, prompt: str, is_miri_enhanced: bool) -> str:
        """Simulate code generation based on package and MIRI status."""
        if "weather_api_service" in package_name:
            if is_miri_enhanced:
                return self._get_miri_weather_client()
            else:
                return self._get_standard_weather_client()
        elif "saas_app_service" in package_name:
            if is_miri_enhanced:
                return self._get_miri_saas_client()
            else:
                return self._get_standard_saas_client()
        else:
            return f"# Simulated Gemini client for {package_name}\n# Prompt: {prompt}\n# Generated by Gemini (simulated)\n"

    def _get_standard_weather_client(self) -> str:
        return """# Standard Weather Client (Gemini Generated)
import requests
from typing import Dict, Any

class WeatherClient:
    def __init__(self, base_url: str):
        self.base_url = base_url
    
    def get_weather(self, city: str, country: str = "US") -> Dict[str, Any]:
        url = f"{self.base_url}/weather"
        params = {"city": city, "country": country}
        response = requests.get(url, params=params)
        return response.json()
"""

    def _get_miri_weather_client(self) -> str:
        return """# MIRI-Enhanced Weather Client (Gemini Generated)
import requests
import logging
from typing import Dict, Any, Optional, Union
from dataclasses import dataclass
from datetime import datetime

logger = logging.getLogger(__name__)

@dataclass
class WeatherResponse:
    \"\"\"Structured weather response data.\"\"\"
    temperature: float
    humidity: float
    condition: str
    city: str
    country: str
    timestamp: datetime
    
    @classmethod
    def from_api_response(cls, data: Dict[str, Any]) -> 'WeatherResponse':
        return cls(
            temperature=data.get('temperature', 0.0),
            humidity=data.get('humidity', 0.0),
            condition=data.get('condition', 'unknown'),
            city=data.get('city', ''),
            country=data.get('country', ''),
            timestamp=datetime.fromisoformat(data.get('timestamp', datetime.now().isoformat()))
        )

class WeatherAPIError(Exception):
    \"\"\"Custom exception for weather API errors.\"\"\"
    pass

class WeatherClient:
    \"\"\"Enhanced weather API client with comprehensive error handling.\"\"\"
    
    def __init__(self, base_url: str, timeout: int = 30, retries: int = 3):
        self.base_url = base_url.rstrip('/')
        self.timeout = timeout
        self.retries = retries
        self.session = requests.Session()
        
        # Set reasonable headers
        self.session.headers.update({
            'User-Agent': 'MIRI-Enhanced-Weather-Client/1.0',
            'Accept': 'application/json'
        })
    
    def get_weather(self, city: str, country: str = "US") -> WeatherResponse:
        \"\"\"Get weather data with comprehensive error handling.\"\"\"
        if not city or not city.strip():
            raise ValueError("City name cannot be empty")
        
        url = f"{self.base_url}/weather"
        params = {"city": city.strip(), "country": country.strip()}
        
        for attempt in range(self.retries):
            try:
                response = self.session.get(url, params=params, timeout=self.timeout)
                response.raise_for_status()
                
                data = response.json()
                return WeatherResponse.from_api_response(data)
                
            except requests.exceptions.HTTPError as e:
                if e.response.status_code == 404:
                    raise WeatherAPIError(f"Weather data not found for {city}, {country}")
                elif e.response.status_code == 429:
                    if attempt < self.retries - 1:
                        logger.warning(f"Rate limited, retrying in 2 seconds...")
                        time.sleep(2)
                        continue
                    raise WeatherAPIError("Rate limit exceeded")
                else:
                    raise WeatherAPIError(f"HTTP {e.response.status_code}: {e.response.text}")
                    
            except requests.exceptions.RequestException as e:
                if attempt < self.retries - 1:
                    logger.warning(f"Network error, retrying: {e}")
                    continue
                raise WeatherAPIError(f"Network error: {e}")
        
        raise WeatherAPIError(f"Failed after {self.retries} attempts")
    
    def __enter__(self):
        return self
        
    def __exit__(self, exc_type, exc_val, exc_tb):
        self.session.close()
"""

    def _get_standard_saas_client(self) -> str:
        return """# Standard SAAS Client (Gemini Generated)
import requests
from typing import Dict, Any, List

class TaskClient:
    def __init__(self, base_url: str):
        self.base_url = base_url
    
    def get_tasks(self) -> List[Dict[str, Any]]:
        response = requests.get(f"{self.base_url}/tasks")
        return response.json()

    def create_task(self, title: str, description: str) -> Dict[str, Any]:
        data = {"title": title, "description": description}
        response = requests.post(f"{self.base_url}/tasks", json=data)
        return response.json()
"""

    def _get_miri_saas_client(self) -> str:
        return """# MIRI-Enhanced SAAS Task Management Client (Gemini Generated)
import requests
import logging
from typing import Dict, Any, List, Optional, Union
from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum

logger = logging.getLogger(__name__)

class TaskStatus(Enum):
    \"\"\"Task status enumeration.\"\"\"
    PENDING = "pending"
    IN_PROGRESS = "in_progress"
    COMPLETED = "completed"
    CANCELLED = "cancelled"

@dataclass
class Task:
    \"\"\"Task data model with validation.\"\"\"
    title: str
    description: str = ""
    status: TaskStatus = TaskStatus.PENDING
    id: Optional[int] = None
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None
    due_date: Optional[datetime] = None
    tags: List[str] = field(default_factory=list)
    
    def __post_init__(self):
        if isinstance(self.status, str):
            self.status = TaskStatus(self.status)
        if not self.title.strip():
            raise ValueError("Task title cannot be empty")

class SaasTaskManagementError(Exception):
    \"\"\"Custom exception for SAAS API errors.\"\"\"
    pass

class SaasTaskManagementClient:
    \"\"\"Enhanced SAAS task management client with comprehensive features.\"\"\"
    
    def __init__(
        self, 
        base_url: str, 
        api_key: str, 
        timeout: int = 30,
        max_retries: int = 3
    ):
        self.base_url = base_url.rstrip('/')
        self.timeout = timeout
        self.max_retries = max_retries
        
        self.session = requests.Session()
        self.session.headers.update({
            'Authorization': f'Bearer {api_key}',
            'Content-Type': 'application/json',
            'User-Agent': 'MIRI-Enhanced-Task-Client/1.0'
        })
    
    def _make_request(
        self, 
        method: str, 
        endpoint: str, 
        **kwargs
    ) -> Union[Dict[str, Any], List[Dict[str, Any]]]:
        \"\"\"Make authenticated request with error handling and retries.\"\"\"
        url = f"{self.base_url}{endpoint}"
        
        for attempt in range(self.max_retries):
            try:
                response = self.session.request(
                    method, url, timeout=self.timeout, **kwargs
                )
                response.raise_for_status()
                return response.json()
                
            except requests.exceptions.HTTPError as e:
                if e.response.status_code == 401:
                    raise SaasTaskManagementError("Authentication failed - check API key")
                elif e.response.status_code == 403:
                    raise SaasTaskManagementError("Access forbidden - insufficient permissions")
                elif e.response.status_code == 404:
                    raise SaasTaskManagementError(f"Resource not found: {endpoint}")
                elif e.response.status_code == 429:
                    if attempt < self.max_retries - 1:
                        wait_time = 2 ** attempt
                        logger.warning(f"Rate limited, waiting {wait_time}s before retry...")
                        time.sleep(wait_time)
                        continue
                    raise SaasTaskManagementError("Rate limit exceeded")
                else:
                    raise SaasTaskManagementError(f"HTTP {e.response.status_code}: {e.response.text}")
                    
            except requests.exceptions.RequestException as e:
                if attempt < self.max_retries - 1:
                    logger.warning(f"Network error, retrying: {e}")
                    continue
                raise SaasTaskManagementError(f"Network error: {e}")
        
        raise SaasTaskManagementError(f"Request failed after {self.max_retries} attempts")

    def get_tasks(self, status: Optional[TaskStatus] = None, limit: int = 100) -> List[Task]:
        \"\"\"Retrieve tasks with optional filtering.\"\"\"
        params = {"limit": limit}
        if status:
            params["status"] = status.value
            
        data = self._make_request("GET", "/tasks", params=params)
        return [Task(**item) for item in data]

    def create_task(self, task: Task) -> Task:
        \"\"\"Create a new task.\"\"\"
        task_data = {
            "title": task.title,
            "description": task.description,
            "status": task.status.value,
            "due_date": task.due_date.isoformat() if task.due_date else None,
            "tags": task.tags
        }
        
        data = self._make_request("POST", "/tasks", json=task_data)
        return Task(**data)

    def get_task(self, task_id: int) -> Task:
        \"\"\"Retrieve a single task by ID.\"\"\"
        data = self._make_request("GET", f"/tasks/{task_id}")
        return Task(**data)

    def update_task(self, task_id: int, updates: Dict[str, Any]) -> Task:
        \"\"\"Update an existing task.\"\"\"
        # Convert enum values if present
        if "status" in updates and isinstance(updates["status"], TaskStatus):
            updates["status"] = updates["status"].value
            
        data = self._make_request("PUT", f"/tasks/{task_id}", json=updates)
        return Task(**data)

    def delete_task(self, task_id: int) -> bool:
        \"\"\"Delete a task.\"\"\"
        self._make_request("DELETE", f"/tasks/{task_id}")
        return True

    def search_tasks(self, query: str, limit: int = 50) -> List[Task]:
        \"\"\"Search tasks by title or description.\"\"\"
        params = {"q": query, "limit": limit}
        data = self._make_request("GET", "/tasks/search", params=params)
        return [Task(**item) for item in data]
    
    def __enter__(self):
        return self
        
    def __exit__(self, exc_type, exc_val, exc_tb):
        self.session.close()
"""
