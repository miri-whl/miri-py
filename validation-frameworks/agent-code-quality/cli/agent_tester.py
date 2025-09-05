#!/usr/bin/env python3
"""CLI tool for running agent code generation tests."""

import argparse
import yaml
from pathlib import Path
import sys
import json
from typing import Dict, Any, List

# Add parent directory to path for imports
sys.path.insert(0, str(Path(__file__).parent.parent))

from agents.base_agent import BaseAgent, GenerationResult
from agents.anthropic_agent import AnthropicAgent


class AgentTester:
    """Main testing orchestrator for agent code generation."""
    
    def __init__(self, config_dir: Path):
        """Initialize with configuration directory."""
        self.config_dir = config_dir
        self.models_config = self._load_config("models.yaml")
        self.prompts_config = self._load_config("prompts.yaml")
        self.agents = {}
        self._initialize_agents()
    
    def _load_config(self, filename: str) -> Dict[str, Any]:
        """Load YAML configuration file."""
        config_path = self.config_dir / filename
        if not config_path.exists():
            raise FileNotFoundError(f"Configuration file not found: {config_path}")
        
        with open(config_path, 'r') as f:
            return yaml.safe_load(f)
    
    def _initialize_agents(self) -> None:
        """Initialize available agents based on configuration."""
        models = self.models_config.get("models", {})
        
        # Initialize Anthropic agents
        if "anthropic" in models:
            for model_name, model_config in models["anthropic"].items():
                agent_key = f"anthropic.{model_name}"
                self.agents[agent_key] = AnthropicAgent(model_config)
        
        # TODO: Add other agents (OpenAI, Google, xAI) as needed
        print(f"Initialized {len(self.agents)} agents")
    
    def get_available_models(self) -> List[str]:
        """Get list of available model names."""
        return list(self.agents.keys())
    
    def get_available_prompts(self) -> List[str]:
        """Get list of available prompt names."""
        return list(self.prompts_config.get("prompts", {}).keys())
    
    def get_available_packages(self) -> List[str]:
        """Get list of available test packages."""
        packages = []
        
        # Check standard WHLs
        standard_dir = Path("test-packages/standard-whls")
        if standard_dir.exists():
            for whl_file in standard_dir.glob("*.whl"):
                package_name = whl_file.stem.split("-")[0]
                packages.append(package_name)
        
        return list(set(packages))  # Remove duplicates
    
    def run_single_test(
        self,
        model_name: str,
        prompt_name: str,
        package_name: str,
        package_type: str = "standard"
    ) -> GenerationResult:
        """Run a single code generation test."""
        
        # Validate inputs
        if model_name not in self.agents:
            raise ValueError(f"Model '{model_name}' not available. Available: {self.get_available_models()}")
        
        if prompt_name not in self.prompts_config["prompts"]:
            raise ValueError(f"Prompt '{prompt_name}' not found. Available: {self.get_available_prompts()}")
        
        # Get agent and prompt
        agent = self.agents[model_name]
        prompt_config = self.prompts_config["prompts"][prompt_name]
        prompt_template = prompt_config["template"]
        
        # Find package file
        package_path = self._find_package_path(package_name, package_type)
        if not package_path:
            raise ValueError(f"Package '{package_name}' of type '{package_type}' not found")
        
        # Extract package context
        package_context = agent._extract_package_context(package_path)
        package_context.update({
            "prompt_name": prompt_name,
            "package_name": package_name,
            "package_type": package_type
        })
        
        print(f"🤖 Running test:")
        print(f"   Model: {model_name}")
        print(f"   Prompt: {prompt_name}")
        print(f"   Package: {package_name} ({package_type})")
        print(f"   Path: {package_path}")
        
        # Generate code
        result = agent.generate_code(prompt_template, package_context)
        
        # Save result
        output_dir = self._get_output_dir(package_type, package_name, model_name, prompt_name)
        result.save_to_file(output_dir)
        
        print(f"✅ Generation complete!")
        print(f"   Output: {output_dir}")
        print(f"   Execution time: {result.execution_time:.2f}s")
        if result.error:
            print(f"   Error: {result.error}")
        
        return result
    
    def run_comparison_test(
        self,
        model_name: str,
        prompt_name: str,
        package_name: str
    ) -> Dict[str, GenerationResult]:
        """Run comparison test between standard and MIRI packages."""
        
        results = {}
        
        # Test standard package
        try:
            print("\n🔄 Testing Standard package...")
            results["standard"] = self.run_single_test(
                model_name, prompt_name, package_name, "standard"
            )
        except Exception as e:
            print(f"❌ Standard test failed: {e}")
            results["standard"] = None
        
        # Test MIRI package
        try:
            print("\n🔄 Testing MIRI package...")
            results["miri"] = self.run_single_test(
                model_name, prompt_name, package_name, "miri"
            )
        except Exception as e:
            print(f"❌ MIRI test failed: {e}")
            results["miri"] = None
        
        # Generate comparison report
        self._generate_comparison_report(results, model_name, prompt_name, package_name)
        
        return results
    
    def run_batch_tests(
        self,
        model_name: str,
        package_name: str
    ) -> Dict[str, GenerationResult]:
        """Run all prompts for a given model and package."""
        
        results = {}
        prompts = self.get_available_prompts()
        
        print(f"🔄 Running batch tests:")
        print(f"   Model: {model_name}")
        print(f"   Package: {package_name}")
        print(f"   Prompts: {len(prompts)}")
        
        for prompt_name in prompts:
            print(f"\n--- Testing prompt: {prompt_name} ---")
            try:
                result = self.run_single_test(model_name, prompt_name, package_name)
                results[prompt_name] = result
            except Exception as e:
                print(f"❌ Prompt {prompt_name} failed: {e}")
                results[prompt_name] = None
        
        return results
    
    def _find_package_path(self, package_name: str, package_type: str) -> Path:
        """Find the path to a package file."""
        
        if package_type == "standard":
            search_dir = Path("test-packages/standard-whls")
        elif package_type == "miri":
            search_dir = Path("test-packages/miri-enhanced-whls")
        else:
            raise ValueError(f"Unknown package type: {package_type}")
        
        if not search_dir.exists():
            return None
        
        # Look for WHL files starting with package name
        for whl_file in search_dir.glob(f"{package_name}*.whl"):
            return whl_file
        
        return None
    
    def _get_output_dir(
        self,
        package_type: str,
        package_name: str,
        model_name: str,
        prompt_name: str
    ) -> Path:
        """Get output directory for results."""
        
        base_dir = Path("results")
        if package_type == "standard":
            results_dir = base_dir / "standard-whl-results"
        else:
            results_dir = base_dir / "miri-whl-results"
        
        return results_dir / package_name / model_name / prompt_name
    
    def _generate_comparison_report(
        self,
        results: Dict[str, GenerationResult],
        model_name: str,
        prompt_name: str,
        package_name: str
    ) -> None:
        """Generate a comparison report between standard and MIRI results."""
        
        report_dir = Path("results/comparisons") / package_name / model_name / prompt_name
        report_dir.mkdir(parents=True, exist_ok=True)
        
        report = {
            "model": model_name,
            "prompt": prompt_name,
            "package": package_name,
            "timestamp": time.time(),
            "results": {}
        }
        
        for result_type, result in results.items():
            if result:
                report["results"][result_type] = {
                    "execution_time": result.execution_time,
                    "code_length": len(result.generated_code),
                    "has_error": result.error is not None,
                    "token_usage": result.token_usage
                }
            else:
                report["results"][result_type] = {"error": "Test failed"}
        
        # Save comparison report
        report_file = report_dir / "comparison_report.json"
        with open(report_file, 'w') as f:
            json.dump(report, f, indent=2)
        
        print(f"📊 Comparison report saved: {report_file}")


def main():
    """Main CLI entry point."""
    parser = argparse.ArgumentParser(description="Agent Code Generation Tester")
    
    subparsers = parser.add_subparsers(dest="command", help="Available commands")
    
    # Run single test
    run_parser = subparsers.add_parser("run", help="Run single test")
    run_parser.add_argument("--model", required=True, help="Model name")
    run_parser.add_argument("--prompt", required=True, help="Prompt name")
    run_parser.add_argument("--package", required=True, help="Package name")
    run_parser.add_argument("--type", default="standard", choices=["standard", "miri"], help="Package type")
    
    # Run comparison test
    compare_parser = subparsers.add_parser("compare", help="Run comparison test")
    compare_parser.add_argument("--model", required=True, help="Model name")
    compare_parser.add_argument("--prompt", required=True, help="Prompt name")
    compare_parser.add_argument("--package", required=True, help="Package name")
    
    # Run batch tests
    batch_parser = subparsers.add_parser("batch", help="Run batch tests")
    batch_parser.add_argument("--model", required=True, help="Model name")
    batch_parser.add_argument("--package", required=True, help="Package name")
    
    # List available options
    list_parser = subparsers.add_parser("list", help="List available models/prompts/packages")
    list_parser.add_argument("--type", choices=["models", "prompts", "packages"], help="What to list")
    
    args = parser.parse_args()
    
    if not args.command:
        parser.print_help()
        return
    
    try:
        # Initialize tester
        config_dir = Path("config")
        tester = AgentTester(config_dir)
        
        if args.command == "run":
            tester.run_single_test(args.model, args.prompt, args.package, args.type)
        
        elif args.command == "compare":
            tester.run_comparison_test(args.model, args.prompt, args.package)
        
        elif args.command == "batch":
            tester.run_batch_tests(args.model, args.package)
        
        elif args.command == "list":
            if args.type == "models" or not args.type:
                print("Available models:", tester.get_available_models())
            if args.type == "prompts" or not args.type:
                print("Available prompts:", tester.get_available_prompts())
            if args.type == "packages" or not args.type:
                print("Available packages:", tester.get_available_packages())
    
    except Exception as e:
        print(f"❌ Error: {e}")
        sys.exit(1)


if __name__ == "__main__":
    main()
