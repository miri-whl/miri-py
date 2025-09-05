"""OpenAI GPT model agent for code generation testing."""

import os
import time
from typing import Any, Optional

from .base_agent import BaseAgent, GenerationResult


class OpenAIAgent(BaseAgent):
    """Agent for OpenAI GPT models."""

    def __init__(
        self, model_config: dict[str, Any], api_key: Optional[str] = None
    ) -> None:
        """Initialize OpenAI agent."""
        super().__init__(model_config, api_key)
        self.api_key = api_key or os.getenv("OPENAI_API_KEY")

        if not self.api_key:
            raise ValueError(
                "OpenAI API key not found. Set OPENAI_API_KEY environment variable."
            )

    def is_available(self) -> bool:
        """Check if OpenAI API is available."""
        try:
            import openai

            return bool(self.api_key)
        except ImportError:
            return False

    def generate_code(
        self, prompt: str, package_context: dict[str, Any]
    ) -> GenerationResult:
        """Generate code using OpenAI GPT models."""
        if not self.is_available():
            return GenerationResult(
                model_name=self.model_name,
                prompt_name="unknown",
                package_name=package_context.get("package_name", "unknown"),
                generated_code="",
                success=False,
                execution_time_s=0.0,
                token_usage={"input_tokens": 0, "output_tokens": 0, "total_tokens": 0},
                metadata={"error": "OpenAI API not available"},
            )

        try:
            import openai

            # Initialize client
            client = openai.OpenAI(api_key=self.api_key)

            # Format the prompt with package context
            formatted_prompt = self.format_prompt(prompt, package_context)

            start_time = time.time()

            # Call OpenAI API
            response = client.chat.completions.create(
                model=self.model_name,
                messages=[
                    {
                        "role": "system",
                        "content": "You are an expert Python developer. Generate clean, well-documented, production-ready code.",
                    },
                    {"role": "user", "content": formatted_prompt},
                ],
                max_tokens=self.max_tokens,
                temperature=self.temperature,
            )

            execution_time = time.time() - start_time

            # Extract generated code
            generated_code = response.choices[0].message.content or ""

            # Extract token usage
            usage = response.usage
            token_usage = {
                "input_tokens": usage.prompt_tokens if usage else 0,
                "output_tokens": usage.completion_tokens if usage else 0,
                "total_tokens": usage.total_tokens if usage else 0,
            }

            return GenerationResult(
                model_name=self.model_name,
                prompt_name=package_context.get("prompt_name", "unknown"),
                package_name=package_context.get("package_name", "unknown"),
                generated_code=generated_code,
                success=True,
                execution_time_s=execution_time,
                token_usage=token_usage,
                metadata={
                    "api_mode": "real",
                    "model_config": self.model_config,
                    "response_id": response.id if hasattr(response, "id") else None,
                    "finish_reason": response.choices[0].finish_reason
                    if response.choices
                    else None,
                },
            )

        except Exception as e:
            execution_time = (
                time.time() - start_time if "start_time" in locals() else 0.0
            )

            # Create error file as requested by user
            error_message = f"OpenAI API error: {str(e)}"

            return GenerationResult(
                model_name=self.model_name,
                prompt_name=package_context.get("prompt_name", "unknown"),
                package_name=package_context.get("package_name", "unknown"),
                generated_code=f"# ERROR: {error_message}\n# Failed to generate code using {self.model_name}",
                success=False,
                execution_time_s=execution_time,
                token_usage={"input_tokens": 0, "output_tokens": 0, "total_tokens": 0},
                metadata={
                    "error": error_message,
                    "api_mode": "failed",
                    "model_config": self.model_config,
                },
            )
