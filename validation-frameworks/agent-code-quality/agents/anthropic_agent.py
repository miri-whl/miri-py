"""Anthropic Claude agent for code generation via Cursor/API integration."""

import os
from typing import Dict, Any, Optional
from pathlib import Path
import time

try:
    import anthropic
    ANTHROPIC_AVAILABLE = True
except ImportError:
    ANTHROPIC_AVAILABLE = False

from .base_agent import BaseAgent, GenerationResult


class AnthropicAgent(BaseAgent):
    """Agent for Anthropic Claude models (via API or Cursor integration)."""
    
    def __init__(self, model_config: Dict[str, Any]):
        """Initialize Anthropic agent."""
        super().__init__(model_config)
        self.api_key = os.getenv("ANTHROPIC_API_KEY")
        self.client = None
        
        if ANTHROPIC_AVAILABLE and self.api_key:
            self.client = anthropic.Anthropic(api_key=self.api_key)
    
    def is_available(self) -> bool:
        """Check if Anthropic integration is available."""
        return ANTHROPIC_AVAILABLE and (self.api_key is not None)
    
    def generate_code(
        self, 
        prompt: str, 
        package_context: Dict[str, Any]
    ) -> GenerationResult:
        """Generate code using Claude model."""
        
        start_time = time.time()
        
        if not self.is_available():
            return GenerationResult(
                generated_code="",
                model_name=self.model_name,
                prompt_name=package_context.get("prompt_name", "unknown"),
                package_name=package_context.get("package_name", "unknown"),
                package_type=package_context.get("package_type", "unknown"),
                execution_time=0,
                error="Anthropic API not available - missing API key or library"
            )
        
        try:
            # Format the prompt with package context
            formatted_prompt = self.format_prompt(prompt, package_context)
            
            # Make API call to Claude
            message = self.client.messages.create(
                model=self.model_name,
                max_tokens=self.max_tokens,
                temperature=self.temperature,
                messages=[
                    {
                        "role": "user", 
                        "content": self._create_system_prompt() + "\n\n" + formatted_prompt
                    }
                ]
            )
            
            generated_code = message.content[0].text
            execution_time = time.time() - start_time
            
            # Extract token usage if available
            token_usage = None
            if hasattr(message, 'usage'):
                token_usage = {
                    "input_tokens": message.usage.input_tokens,
                    "output_tokens": message.usage.output_tokens,
                    "total_tokens": message.usage.input_tokens + message.usage.output_tokens
                }
            
            return GenerationResult(
                generated_code=generated_code,
                model_name=self.model_name,
                prompt_name=package_context.get("prompt_name", "unknown"),
                package_name=package_context.get("package_name", "unknown"),
                package_type=package_context.get("package_type", "unknown"),
                execution_time=execution_time,
                token_usage=token_usage,
                metadata={
                    "model_config": self.model_config,
                    "prompt_length": len(formatted_prompt)
                }
            )
            
        except Exception as e:
            return GenerationResult(
                generated_code="",
                model_name=self.model_name,
                prompt_name=package_context.get("prompt_name", "unknown"),
                package_name=package_context.get("package_name", "unknown"),
                package_type=package_context.get("package_type", "unknown"),
                execution_time=time.time() - start_time,
                error=f"Anthropic API error: {str(e)}"
            )
    
    def _create_system_prompt(self) -> str:
        """Create system prompt for Claude."""
        return """You are an expert Python developer creating production-quality client code.

Your task is to analyze a Python package and create a complete, working client that demonstrates how to use the package effectively.

Guidelines:
1. Write clean, readable, production-ready Python code
2. Include proper imports, type hints, and error handling
3. Add comprehensive docstrings
4. Follow PEP 8 style guidelines
5. Create realistic usage examples
6. Handle edge cases and errors gracefully
7. If the package includes MIRI metadata (SDK manifests, usage patterns), use that information to create better integration examples

Return only the Python code, properly formatted and ready to use."""

    def generate_via_cursor_workflow(
        self, 
        prompt: str, 
        package_context: Dict[str, Any]
    ) -> GenerationResult:
        """Alternative: Generate code using Cursor workspace workflow.
        
        This method sets up a workspace for manual Cursor interaction.
        """
        start_time = time.time()
        
        # Create temporary workspace
        workspace_dir = Path("temp-cursor-workspace") / f"claude-{int(time.time())}"
        workspace_dir.mkdir(parents=True, exist_ok=True)
        
        try:
            # Set up workspace with package and prompt
            self._setup_cursor_workspace(workspace_dir, package_context, prompt)
            
            # For now, return instructions for manual execution
            instructions = f"""
# Cursor Workspace Setup Complete

Workspace: {workspace_dir}

## Next Steps:
1. Open this workspace in Cursor: `cursor {workspace_dir}`
2. Read the PROMPT.md file for the generation task
3. Use Cursor's AI to generate the client code
4. Save the result as 'generated_client.py'

## AI Prompt:
{prompt}

## Package Context:
- Package: {package_context.get('package_name', 'unknown')}
- Type: {package_context.get('package_type', 'unknown')}
"""
            
            return GenerationResult(
                generated_code=instructions,
                model_name=f"{self.model_name}-cursor-workflow",
                prompt_name=package_context.get("prompt_name", "unknown"),
                package_name=package_context.get("package_name", "unknown"),
                package_type=package_context.get("package_type", "unknown"),
                execution_time=time.time() - start_time,
                metadata={
                    "workspace_path": str(workspace_dir),
                    "workflow_type": "cursor_manual"
                }
            )
            
        except Exception as e:
            return GenerationResult(
                generated_code="",
                model_name=self.model_name,
                prompt_name=package_context.get("prompt_name", "unknown"),
                package_name=package_context.get("package_name", "unknown"),
                package_type=package_context.get("package_type", "unknown"),
                execution_time=time.time() - start_time,
                error=f"Cursor workflow setup error: {str(e)}"
            )
    
    def _setup_cursor_workspace(
        self, 
        workspace_dir: Path, 
        package_context: Dict[str, Any], 
        prompt: str
    ) -> None:
        """Set up workspace for Cursor interaction."""
        
        # Create prompt file
        prompt_file = workspace_dir / "PROMPT.md"
        prompt_content = f"""# AI Code Generation Task

## Package: {package_context.get('package_name', 'unknown')}
## Type: {package_context.get('package_type', 'unknown')}

## Task:
{prompt}

## Instructions:
1. Use Cursor's AI to generate Python client code for this package
2. Save the result as `generated_client.py` in this directory
3. Include proper imports, type hints, and error handling
4. Make the code production-ready

## Package Information:
- Path: {package_context.get('package_path', 'unknown')}
- Available modules: {package_context.get('available_modules', [])}
- Main classes: {package_context.get('main_classes', [])}

## Success Criteria:
- Code runs without syntax errors
- Demonstrates key package functionality  
- Includes proper error handling
- Has clear documentation
"""
        prompt_file.write_text(prompt_content)
        
        # Copy package if it's a WHL file
        package_path = Path(package_context.get("package_path", ""))
        if package_path.exists() and package_path.suffix == ".whl":
            import shutil
            shutil.copy2(package_path, workspace_dir / package_path.name)
