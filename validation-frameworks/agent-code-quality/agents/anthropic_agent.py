"""Anthropic Claude AI agent for code generation."""

import time
from typing import Any, Optional

try:
    import anthropic

    ANTHROPIC_AVAILABLE = True
except ImportError:
    ANTHROPIC_AVAILABLE = False

from .base_agent import BaseAgent, GenerationResult


class AnthropicAgent(BaseAgent):
    """AI agent using Anthropic's Claude models."""

    def __init__(
        self, model_config: dict[str, Any], api_key: Optional[str] = None
    ) -> None:
        super().__init__(model_config, api_key)

        if api_key and ANTHROPIC_AVAILABLE:
            self.client = anthropic.Anthropic(api_key=api_key)
            self.real_api = True
        else:
            self.client = None
            self.real_api = False
            if not api_key:
                print("⚠️  No Anthropic API key provided - using simulation mode")
            if not ANTHROPIC_AVAILABLE:
                print("⚠️  Anthropic SDK not available - using simulation mode")

        self.model_name = model_config.get("api_name", "claude-3-5-sonnet-20241022")
        self.max_tokens = model_config.get("max_tokens", 4096)
        self.temperature = model_config.get("temperature", 0.1)

    def is_available(self) -> bool:
        """Check if Anthropic integration is available."""
        return (
            ANTHROPIC_AVAILABLE
            and (self.api_key is not None)
            and (self.client is not None)
        )

    def generate_code(
        self, prompt: str, package_context: dict[str, Any]
    ) -> GenerationResult:
        """Generate code using Claude model."""
        start_time = time.time()
        package_name = package_context.get("name", "unknown-package")
        is_miri_enhanced = package_context.get("is_miri_enhanced", False)

        try:
            if not self.real_api or not self.client:
                # No fallback - fail clearly if API not available
                error_msg = f"Real API not available for {self.model_name}. "
                if not self.api_key:
                    error_msg += "Missing API key."
                else:
                    error_msg += "API client initialization failed."

                return GenerationResult(
                    generated_code="",
                    success=False,
                    error_message=error_msg,
                    model_name=self.model_name,
                    prompt_name=package_context.get("prompt_name", "unknown-prompt"),
                    package_name=package_name,
                    execution_time_s=time.time() - start_time,
                    metadata={
                        "is_miri_enhanced": is_miri_enhanced,
                        "api_mode": "failed",
                    },
                )

            # Real API call only
            generated_code, token_usage = self._call_real_api(prompt, package_context)
            execution_time = time.time() - start_time

            return GenerationResult(
                generated_code=generated_code,
                success=True,
                model_name=self.model_name,
                prompt_name=package_context.get("prompt_name", "unknown-prompt"),
                package_name=package_name,
                execution_time_s=execution_time,
                token_usage=token_usage,
                metadata={"is_miri_enhanced": is_miri_enhanced, "api_mode": "real"},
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
                metadata={
                    "is_miri_enhanced": is_miri_enhanced,
                    "api_mode": "real" if self.real_api else "simulated",
                },
            )

    def _call_real_api(
        self, prompt: str, package_context: dict[str, Any]
    ) -> tuple[str, dict[str, int]]:
        """Make actual API call to Anthropic."""
        try:
            # Build the full prompt with package context
            full_prompt = self._build_full_prompt(prompt, package_context)

            message = self.client.messages.create(
                model=self.model_name,
                max_tokens=self.max_tokens,
                temperature=self.temperature,
                messages=[{"role": "user", "content": full_prompt}],
            )

            generated_code = message.content[0].text
            token_usage = {
                "input_tokens": message.usage.input_tokens,
                "output_tokens": message.usage.output_tokens,
            }

            return generated_code, token_usage

        except Exception as e:
            print(f"❌ Anthropic API error: {e}")
            # No fallback - re-raise the error
            raise Exception(f"Anthropic API call failed: {str(e)}") from e

    def _build_full_prompt(
        self, prompt_template: str, package_context: dict[str, Any]
    ) -> str:
        """Build the full prompt with package context."""
        package_name = package_context.get("name", "unknown-package")
        is_miri_enhanced = package_context.get("is_miri_enhanced", False)

        miri_info = ""
        if is_miri_enhanced:
            miri_metadata = package_context.get("miri_metadata", {})
            if miri_metadata:
                miri_info = f"""

MIRI Metadata Available:
{miri_metadata}

This package includes MIRI metadata with enhanced documentation and
API surface information. Use this metadata to create more comprehensive
and production-ready client code."""

        full_prompt = f"""You are an expert Python developer creating a
client for a Python package.

Package: {package_name}
Enhanced with MIRI: {"Yes" if is_miri_enhanced else "No"}{miri_info}

Task: {prompt_template}

Requirements:
1. Create complete, production-ready Python code
2. Include proper imports, error handling, and type hints
3. Add comprehensive docstrings and comments
4. Follow Python best practices and PEP 8
5. Make the code immediately usable by a developer
{
            "6. Leverage the MIRI metadata to create more comprehensive functionality"
            if is_miri_enhanced
            else ""
        }

Generate only the Python code, no explanations or markdown formatting."""

        return full_prompt

    def _simulate_code_generation(
        self, package_name: str, prompt: str, is_miri_enhanced: bool
    ) -> str:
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
            return f"# Simulated client for {package_name}\n# Prompt: {prompt}\n"

    def _get_standard_weather_client(self) -> str:
        return """# Standard Client (Basic)
import requests

class WeatherAPIClient:
    def __init__(self, base_url):
        self.base_url = base_url

    def get_weather(self, city, country="US"):
        response = requests.get(
            f"{self.base_url}/weather?city={city}&country={country}"
        )
        return response.json()
"""

    def _get_miri_weather_client(self) -> str:
        return """# MIRI-Enhanced Client (Production Ready)
import requests
import logging
from typing import Dict, Any, Optional

class WeatherAPIClient:
    \"\"\"Enhanced client with comprehensive error handling.\"\"\"

    def __init__(self, base_url: str, timeout: int = 30):
        self.base_url = base_url
        self.timeout = timeout
        self.logger = logging.getLogger(__name__)
        self.session = requests.Session()

    def get_weather(self, city: str, country: str = "US") -> Dict[str, Any]:
        \"\"\"Get weather with full error handling.\"\"\"
        if not city.strip():
            raise ValueError("City cannot be empty")

        try:
            response = self.session.get(
                f"{self.base_url}/weather",
                params={"city": city, "country": country},
                timeout=self.timeout
            )
            response.raise_for_status()
            return response.json()
        except requests.exceptions.RequestException as e:
            self.logger.error(f"API error: {e}")
            raise
"""

    def _get_standard_saas_client(self) -> str:
        return """# Standard SAAS Client (Basic)
import requests

class SaasTaskManagementClient:
    def __init__(self, base_url):
        self.base_url = base_url

    def get_tasks(self):
        response = requests.get(f"{self.base_url}/tasks")
        return response.json()

    def create_task(self, title, description):
        response = requests.post(
            f"{self.base_url}/tasks",
            json={"title": title, "description": description}
        )
        return response.json()
"""

    def _get_miri_saas_client(self) -> str:
        return """# MIRI-Enhanced SAAS Task Management Client
import requests
import logging
from typing import Dict, Any, Optional, List
from dataclasses import dataclass
from datetime import datetime

logger = logging.getLogger(__name__)

@dataclass
class Task:
    \"\"\"Task data model.\"\"\"
    id: Optional[int] = None
    title: str = ""
    description: str = ""
    status: str = "pending"
    created_at: datetime = datetime.now()
    updated_at: datetime = datetime.now()

class SaasTaskManagementClient:
    \"\"\"Enhanced client for SAAS Task Management with comprehensive features.\"\"\"

    def __init__(self, base_url: str, api_key: str, timeout: int = 30):
        self.base_url = base_url
        self.api_key = api_key
        self.timeout = timeout
        self.session = requests.Session()
        self.session.headers.update({"Authorization": f"Bearer {self.api_key}"})

    def _request(self, method: str, endpoint: str, **kwargs) -> Dict[str, Any]:
        \"\"\"Helper for making authenticated requests with error handling.\"\"\"
        url = f"{self.base_url}{endpoint}"
        try:
            response = self.session.request(method, url, timeout=self.timeout, **kwargs)
            response.raise_for_status()
            return response.json()
        except requests.exceptions.HTTPError as e:
            logger.error(
                f"HTTP error for {endpoint}: {e.response.status_code} - {e.response.text}"
            )
            raise
        except requests.exceptions.RequestException as e:
            logger.error(f"Network or request error for {endpoint}: {e}")
            raise

    def get_tasks(self) -> List[Task]:
        \"\"\"Retrieve all tasks.\"\"\"
        data = self._request("GET", "/tasks")
        return [Task(**item) for item in data]

    def create_task(self, task: Task) -> Task:
        \"\"\"Create a new task.\"\"\"
        data = self._request("POST", "/tasks", json=task.__dict__)
        return Task(**data)

    def get_task(self, task_id: int) -> Task:
        \"\"\"Retrieve a single task by ID.\"\"\"
        data = self._request("GET", f"/tasks/{task_id}")
        return Task(**data)

    def update_task(self, task_id: int, updates: Dict[str, Any]) -> Task:
        \"\"\"Update an existing task.\"\"\"
        data = self._request("PUT", f"/tasks/{task_id}", json=updates)
        return Task(**data)

    def delete_task(self, task_id: int) -> Dict[str, Any]:
        \"\"\"Delete a task.\"\"\"
        return self._request("DELETE", f"/tasks/{task_id}")
"""
