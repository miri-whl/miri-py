"""Base agent interface for AI model integration."""

from abc import ABC, abstractmethod
from typing import Dict, Any, Optional
from pathlib import Path
import time
import json
from dataclasses import dataclass


@dataclass
class GenerationResult:
    """Result of AI code generation."""
    
    generated_code: str
    success: bool
    model_name: str
    prompt_name: str
    package_name: str
    execution_time_s: Optional[float] = None
    token_usage: Optional[Dict[str, int]] = None
    metadata: Optional[Dict[str, Any]] = None
    error_message: Optional[str] = None
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary for JSON serialization."""
        return {
            "generated_code": self.generated_code,
            "model_name": self.model_name,
            "prompt_name": self.prompt_name,
            "package_name": self.package_name,
            "package_type": self.package_type,
            "execution_time": self.execution_time,
            "token_usage": self.token_usage,
            "metadata": self.metadata,
            "error": self.error,
            "timestamp": time.time()
        }
    
    def save_to_file(self, output_path: Path) -> None:
        """Save result to files."""
        output_path.mkdir(parents=True, exist_ok=True)
        
        # Save generated code
        code_file = output_path / "generated_client.py"
        code_file.write_text(self.generated_code)
        
        # Save metadata
        metadata_file = output_path / "generation_metadata.json"
        metadata_file.write_text(json.dumps(self.to_dict(), indent=2))


class BaseAgent(ABC):
    """Base class for AI agent integrations."""
    
    def __init__(self, model_config: Dict[str, Any], api_key: Optional[str] = None):
        """Initialize agent with model configuration."""
        self.model_config = model_config
        self.api_key = api_key
        self.model_name = model_config.get("api_name", "unknown")
        self.max_tokens = model_config.get("max_tokens", 4096)
        self.temperature = model_config.get("temperature", 0.1)
    
    @abstractmethod
    def generate_code(
        self, 
        prompt: str, 
        package_context: Dict[str, Any]
    ) -> GenerationResult:
        """Generate code using the AI model.
        
        Args:
            prompt: The formatted prompt template
            package_context: Context about the package being used
            
        Returns:
            GenerationResult with generated code and metadata
        """
        pass
    
    @abstractmethod
    def is_available(self) -> bool:
        """Check if the agent/model is available and configured."""
        pass
    
    def _measure_execution_time(self, func):
        """Decorator to measure execution time."""
        def wrapper(*args, **kwargs):
            start_time = time.time()
            result = func(*args, **kwargs)
            execution_time = time.time() - start_time
            if hasattr(result, 'execution_time'):
                result.execution_time = execution_time
            return result
        return wrapper
    
    def _extract_package_context(self, package_path: Path) -> Dict[str, Any]:
        """Extract context information from a package.
        
        Args:
            package_path: Path to the package (WHL file or directory)
            
        Returns:
            Dictionary with package context information
        """
        context = {
            "package_name": package_path.stem,
            "package_path": str(package_path),
            "available_modules": [],
            "main_classes": [],
            "api_docs": "",
            "usage_examples": "",
            "features": [],
            "error_scenarios": []
        }
        
        # Extract additional context based on package type
        if package_path.suffix == ".whl":
            context.update(self._extract_whl_context(package_path))
        elif package_path.is_dir():
            context.update(self._extract_dir_context(package_path))
        
        return context
    
    def _extract_whl_context(self, whl_path: Path) -> Dict[str, Any]:
        """Extract context from a WHL file."""
        # TODO: Implement WHL inspection
        # - Extract module names
        # - Find main classes/functions
        # - Look for MIRI metadata
        return {
            "type": "wheel",
            "has_miri_metadata": self._check_for_miri_metadata(whl_path)
        }
    
    def _extract_dir_context(self, dir_path: Path) -> Dict[str, Any]:
        """Extract context from a package directory."""
        # TODO: Implement directory inspection
        # - Find Python files
        # - Extract class/function names
        # - Look for documentation
        return {
            "type": "directory"
        }
    
    def _check_for_miri_metadata(self, package_path: Path) -> bool:
        """Check if package contains MIRI metadata."""
        # TODO: Implement MIRI metadata detection
        # Look for files like sdk-manifest.json, usage-patterns.json
        return "miri" in package_path.name.lower()
    
    def format_prompt(
        self, 
        prompt_template: str, 
        package_context: Dict[str, Any]
    ) -> str:
        """Format prompt template with package context."""
        try:
            return prompt_template.format(**package_context)
        except KeyError as e:
            # Handle missing template variables gracefully
            print(f"Warning: Missing template variable {e}")
            return prompt_template
