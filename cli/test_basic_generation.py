#!/usr/bin/env python3
"""Test basic code generation without requiring API keys."""

import sys
from pathlib import Path

# Add parent directory to path for imports
sys.path.insert(0, str(Path(__file__).parent.parent))

from agents.base_agent import GenerationResult

def test_mock_generation():
    """Test basic generation workflow with mock data."""
    
    print("🧪 Testing Basic Code Generation Workflow")
    print("=========================================")
    
    # Mock a simple code generation result
    mock_result = GenerationResult(
        generated_code="""# Mock Generated Client Code
import requests
from typing import Optional, Dict, Any

class WeatherAPIClient:
    \"\"\"Client for Weather API service.\"\"\"
    
    def __init__(self, base_url: str = "http://localhost:8000"):
        self.base_url = base_url
        self.session = requests.Session()
    
    def get_weather(self, city: str, country: str = "US") -> Dict[str, Any]:
        \"\"\"Get weather information for a city.\"\"\"
        url = f"{self.base_url}/weather"
        params = {"city": city, "country": country}
        
        response = self.session.get(url, params=params)
        response.raise_for_status()
        
        return response.json()
    
    def health_check(self) -> Dict[str, Any]:
        \"\"\"Check API health status.\"\"\"
        url = f"{self.base_url}/health"
        response = self.session.get(url)
        response.raise_for_status()
        
        return response.json()

# Example usage
if __name__ == "__main__":
    client = WeatherAPIClient()
    try:
        weather = client.get_weather("San Francisco", "US")
        print(f"Weather: {weather}")
    except Exception as e:
        print(f"Error: {e}")
""",
        model_name="mock-model",
        prompt_name="prompt-1-basic-client",
        package_name="weather_api_service",
        package_type="standard",
        execution_time=1.5,
        metadata={
            "mock_test": True,
            "code_length": 1200
        }
    )
    
    # Test saving the result
    output_dir = Path("results/mock-test")
    mock_result.save_to_file(output_dir)
    
    print(f"✅ Mock generation successful!")
    print(f"📁 Code saved to: {output_dir / 'generated_client.py'}")
    print(f"📊 Metadata saved to: {output_dir / 'generation_metadata.json'}")
    print(f"⏱️  Execution time: {mock_result.execution_time}s")
    print(f"📝 Code length: {len(mock_result.generated_code)} characters")
    
    # Show the generated code
    print("\n📄 Generated Code Preview:")
    print("-" * 50)
    lines = mock_result.generated_code.split('\n')
    for i, line in enumerate(lines[:10], 1):
        print(f"{i:2d}: {line}")
    if len(lines) > 10:
        print(f"... ({len(lines) - 10} more lines)")
    
    return mock_result

def test_comparison_workflow():
    """Test the comparison workflow between standard and MIRI."""
    
    print("\n🔄 Testing Comparison Workflow")
    print("==============================")
    
    # Mock standard result
    standard_result = GenerationResult(
        generated_code="# Standard package client code (basic)",
        model_name="mock-model",
        prompt_name="prompt-1-basic-client", 
        package_name="weather_api_service",
        package_type="standard",
        execution_time=1.2,
        metadata={"approach": "standard"}
    )
    
    # Mock MIRI result (should be better)
    miri_result = GenerationResult(
        generated_code="""# MIRI-enhanced package client code (comprehensive)
# Generated using MIRI metadata for better integration

import requests
from typing import Optional, Dict, Any, List
import logging

class WeatherAPIClient:
    \"\"\"Enhanced client for Weather API service.
    
    This client was generated using MIRI metadata which provides:
    - Complete API surface understanding
    - Usage patterns and best practices
    - Error handling strategies
    - Integration examples
    \"\"\"
    
    def __init__(self, base_url: str = "http://localhost:8000", timeout: int = 30):
        self.base_url = base_url
        self.timeout = timeout
        self.session = requests.Session()
        self.logger = logging.getLogger(__name__)
    
    def get_weather(self, city: str, country: str = "US") -> Dict[str, Any]:
        \"\"\"Get weather information for a city.
        
        Args:
            city: City name
            country: Country code (default: US)
            
        Returns:
            Weather data including temperature, humidity, description
            
        Raises:
            requests.HTTPError: If API request fails
            ValueError: If city/country parameters are invalid
        \"\"\"
        if not city or not city.strip():
            raise ValueError("City name cannot be empty")
            
        url = f"{self.base_url}/weather"
        params = {"city": city.strip(), "country": country.upper()}
        
        try:
            response = self.session.get(url, params=params, timeout=self.timeout)
            response.raise_for_status()
            return response.json()
        except requests.exceptions.Timeout:
            self.logger.error(f"Timeout getting weather for {city}, {country}")
            raise
        except requests.exceptions.RequestException as e:
            self.logger.error(f"API error: {e}")
            raise
""",
        model_name="mock-model",
        prompt_name="prompt-1-basic-client",
        package_name="weather_api_service", 
        package_type="miri",
        execution_time=2.1,
        metadata={
            "approach": "miri_enhanced",
            "used_miri_metadata": True,
            "enhancements": ["error_handling", "logging", "validation", "documentation"]
        }
    )
    
    # Save both results
    standard_result.save_to_file(Path("results/comparison/standard"))
    miri_result.save_to_file(Path("results/comparison/miri"))
    
    # Compare results
    print("📊 Comparison Results:")
    print(f"Standard code length: {len(standard_result.generated_code)} chars")
    print(f"MIRI code length: {len(miri_result.generated_code)} chars")
    print(f"Standard execution time: {standard_result.execution_time}s")
    print(f"MIRI execution time: {miri_result.execution_time}s")
    
    improvement = len(miri_result.generated_code) / len(standard_result.generated_code)
    print(f"MIRI code enhancement: {improvement:.1f}x more comprehensive")
    
    return {"standard": standard_result, "miri": miri_result}

if __name__ == "__main__":
    print("🚀 Agent Testing Framework - Basic Generation Test")
    print("=" * 60)
    
    # Test 1: Basic generation
    test_mock_generation()
    
    # Test 2: Comparison workflow  
    test_comparison_workflow()
    
    print("\n✅ All tests completed successfully!")
    print("🎯 Framework is ready for real agent integration")
    print("\nNext steps:")
    print("1. Add API keys for real models (Anthropic, OpenAI, etc.)")
    print("2. Test with real AI agents")
    print("3. Run comparative analysis")
