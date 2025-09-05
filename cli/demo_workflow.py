#!/usr/bin/env python3
"""Demo workflow showing agent testing capabilities."""

import json
import time
from pathlib import Path
from typing import Dict, Any

def create_mock_generation_result(
    package_name: str,
    package_type: str,
    prompt_name: str,
    model_name: str = "mock-claude-3.5-sonnet"
) -> Dict[str, Any]:
    """Create a mock generation result."""
    
    # Different code quality based on package type
    if package_type == "miri":
        code_template = f'''# Enhanced {package_name} Client (MIRI-Generated)
"""
This client was generated using MIRI metadata, providing:
- Complete API surface understanding
- Usage patterns and best practices  
- Comprehensive error handling
- Production-ready code structure
"""

import requests
import logging
from typing import Optional, Dict, Any, List
from dataclasses import dataclass
from enum import Enum

logger = logging.getLogger(__name__)

@dataclass
class APIResponse:
    """Structured API response."""
    data: Dict[str, Any]
    status_code: int
    headers: Dict[str, str]

class {package_name.title().replace('_', '')}Client:
    """Enhanced client for {package_name} API."""
    
    def __init__(self, base_url: str, api_key: Optional[str] = None, timeout: int = 30):
        self.base_url = base_url.rstrip('/')
        self.api_key = api_key
        self.timeout = timeout
        self.session = requests.Session()
        
        if api_key:
            self.session.headers.update({{"Authorization": f"Bearer {{api_key}}"}})
    
    def _make_request(self, method: str, endpoint: str, **kwargs) -> APIResponse:
        """Make HTTP request with comprehensive error handling."""
        url = f"{{self.base_url}}/{{endpoint.lstrip('/')}}"
        
        try:
            response = self.session.request(
                method=method,
                url=url,
                timeout=self.timeout,
                **kwargs
            )
            response.raise_for_status()
            
            return APIResponse(
                data=response.json() if response.content else {{}},
                status_code=response.status_code,
                headers=dict(response.headers)
            )
            
        except requests.exceptions.Timeout:
            logger.error(f"Request timeout for {{method}} {{url}}")
            raise
        except requests.exceptions.HTTPError as e:
            logger.error(f"HTTP error {{e.response.status_code}}: {{e}}")
            raise
        except requests.exceptions.RequestException as e:
            logger.error(f"Request failed: {{e}}")
            raise
    
    def health_check(self) -> Dict[str, Any]:
        """Check API health status."""
        response = self._make_request("GET", "/health")
        return response.data
    
    # Additional methods would be generated based on MIRI metadata...
'''
        execution_time = 2.5  # MIRI takes longer but produces better code
        
    else:  # standard
        code_template = f'''# Basic {package_name} Client
import requests

class {package_name.title().replace('_', '')}Client:
    def __init__(self, base_url):
        self.base_url = base_url
    
    def get_data(self):
        response = requests.get(f"{{self.base_url}}/api/data")
        return response.json()
    
    def health_check(self):
        response = requests.get(f"{{self.base_url}}/health")
        return response.json()
'''
        execution_time = 1.2  # Standard is faster but basic
    
    return {
        "generated_code": code_template,
        "model_name": model_name,
        "prompt_name": prompt_name,
        "package_name": package_name,
        "package_type": package_type,
        "execution_time": execution_time,
        "token_usage": {
            "input_tokens": 1500 if package_type == "miri" else 800,
            "output_tokens": 2200 if package_type == "miri" else 600,
            "total_tokens": 3700 if package_type == "miri" else 1400
        },
        "metadata": {
            "code_length": len(code_template),
            "has_error_handling": package_type == "miri",
            "has_type_hints": package_type == "miri",
            "has_logging": package_type == "miri",
            "production_ready": package_type == "miri"
        },
        "timestamp": time.time()
    }

def save_generation_result(result: Dict[str, Any], output_dir: Path) -> None:
    """Save generation result to files."""
    output_dir.mkdir(parents=True, exist_ok=True)
    
    # Save generated code
    code_file = output_dir / "generated_client.py"
    code_file.write_text(result["generated_code"])
    
    # Save metadata
    metadata = {k: v for k, v in result.items() if k != "generated_code"}
    metadata_file = output_dir / "generation_metadata.json"
    metadata_file.write_text(json.dumps(metadata, indent=2))

def demo_single_generation():
    """Demo single code generation."""
    print("🤖 Demo: Single Code Generation")
    print("=" * 40)
    
    # Generate code for weather API with standard package
    result = create_mock_generation_result(
        package_name="weather_api_service",
        package_type="standard", 
        prompt_name="prompt-1-basic-client",
        model_name="claude-3.5-sonnet"
    )
    
    # Save result
    output_dir = Path("results/demo/weather-api/claude-3.5-sonnet/prompt-1-basic-client")
    save_generation_result(result, output_dir)
    
    print(f"✅ Generated code for {result['package_name']}")
    print(f"📁 Saved to: {output_dir}")
    print(f"⏱️  Execution time: {result['execution_time']}s")
    print(f"📊 Code length: {result['metadata']['code_length']} characters")
    print(f"🔧 Token usage: {result['token_usage']['total_tokens']} tokens")

def demo_comparison():
    """Demo comparison between standard and MIRI packages."""
    print("\n⚖️  Demo: Standard vs MIRI Comparison")
    print("=" * 40)
    
    package_name = "weather_api_service"
    prompt_name = "prompt-2-comprehensive"
    model_name = "claude-3.5-sonnet"
    
    # Generate with standard package
    print("🔄 Generating with Standard package...")
    standard_result = create_mock_generation_result(
        package_name=package_name,
        package_type="standard",
        prompt_name=prompt_name,
        model_name=model_name
    )
    
    # Generate with MIRI package  
    print("🔄 Generating with MIRI package...")
    miri_result = create_mock_generation_result(
        package_name=package_name,
        package_type="miri",
        prompt_name=prompt_name,
        model_name=model_name
    )
    
    # Save results
    standard_dir = Path(f"results/comparison/{package_name}/standard/{model_name}/{prompt_name}")
    miri_dir = Path(f"results/comparison/{package_name}/miri/{model_name}/{prompt_name}")
    
    save_generation_result(standard_result, standard_dir)
    save_generation_result(miri_result, miri_dir)
    
    # Compare results
    print("\n📊 Comparison Results:")
    print("-" * 30)
    
    metrics = [
        ("Code Length", standard_result["metadata"]["code_length"], miri_result["metadata"]["code_length"], "chars"),
        ("Execution Time", standard_result["execution_time"], miri_result["execution_time"], "s"),
        ("Total Tokens", standard_result["token_usage"]["total_tokens"], miri_result["token_usage"]["total_tokens"], "tokens"),
        ("Error Handling", standard_result["metadata"]["has_error_handling"], miri_result["metadata"]["has_error_handling"], "bool"),
        ("Type Hints", standard_result["metadata"]["has_type_hints"], miri_result["metadata"]["has_type_hints"], "bool"),
        ("Production Ready", standard_result["metadata"]["production_ready"], miri_result["metadata"]["production_ready"], "bool")
    ]
    
    for metric, standard_val, miri_val, unit in metrics:
        if isinstance(standard_val, bool):
            std_display = "✅" if standard_val else "❌"
            miri_display = "✅" if miri_val else "❌"
            print(f"{metric:15s}: Standard {std_display}  |  MIRI {miri_display}")
        else:
            improvement = (miri_val / standard_val) if standard_val > 0 else 0
            print(f"{metric:15s}: Standard {standard_val:>6} {unit} |  MIRI {miri_val:>6} {unit} ({improvement:.1f}x)")
    
    # Calculate overall quality score
    miri_advantages = sum([
        miri_result["metadata"]["has_error_handling"],
        miri_result["metadata"]["has_type_hints"], 
        miri_result["metadata"]["has_logging"],
        miri_result["metadata"]["production_ready"]
    ])
    
    print(f"\n🎯 MIRI Advantages: {miri_advantages}/4 quality improvements")
    print(f"📈 Code comprehensiveness: {miri_result['metadata']['code_length'] / standard_result['metadata']['code_length']:.1f}x more detailed")

def demo_batch_testing():
    """Demo batch testing across multiple prompts."""
    print("\n🔄 Demo: Batch Testing")
    print("=" * 40)
    
    package_name = "saas_app_service"
    model_name = "claude-3.5-sonnet"
    prompts = ["prompt-1-basic-client", "prompt-2-comprehensive", "prompt-3-error-handling"]
    
    results = {}
    
    for prompt_name in prompts:
        print(f"🔄 Testing prompt: {prompt_name}")
        
        # Test both standard and MIRI
        for package_type in ["standard", "miri"]:
            result = create_mock_generation_result(
                package_name=package_name,
                package_type=package_type,
                prompt_name=prompt_name,
                model_name=model_name
            )
            
            output_dir = Path(f"results/batch/{package_name}/{package_type}/{model_name}/{prompt_name}")
            save_generation_result(result, output_dir)
            
            key = f"{prompt_name}_{package_type}"
            results[key] = result
    
    print(f"\n✅ Batch testing complete!")
    print(f"📊 Generated {len(results)} code samples")
    print(f"📁 Results saved to: results/batch/{package_name}/")

def main():
    """Run all demos."""
    print("🚀 Agent Testing Framework - Demo Workflow")
    print("=" * 60)
    
    # Demo 1: Single generation
    demo_single_generation()
    
    # Demo 2: Comparison
    demo_comparison()
    
    # Demo 3: Batch testing
    demo_batch_testing()
    
    print("\n" + "=" * 60)
    print("✅ All demos completed successfully!")
    print("\n🎯 Key Findings:")
    print("• MIRI packages generate more comprehensive code")
    print("• Better error handling and production readiness")
    print("• Higher token usage but better quality output")
    print("• Framework successfully handles comparison workflows")
    
    print("\n🔧 Next Steps:")
    print("• Add real API keys for live testing")
    print("• Test with actual AI models (Claude, GPT, etc.)")
    print("• Implement quality scoring algorithms")
    print("• Add more sophisticated comparison metrics")

if __name__ == "__main__":
    main()
