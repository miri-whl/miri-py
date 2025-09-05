"""Real agent tester with budget tracking and multiple model support."""

import json
import sys
import time
from pathlib import Path
from typing import Any

import yaml

# Add parent directory to path for imports
sys.path.append(str(Path(__file__).parent.parent))

from agents.anthropic_agent import AnthropicAgent
from agents.environment import get_env_manager
from agents.gemini_agent import GeminiAgent
from agents.openai_agent import OpenAIAgent
from analysis.quality_analyzer import QualityAnalyzer
from budget.budget_tracker import get_budget_tracker


class RealAgentTester:
    """Real agent testing with budget controls and multiple models."""

    def __init__(self) -> None:
        """Initialize the real agent tester."""
        self.env_manager = get_env_manager()
        self.budget_tracker = get_budget_tracker()
        self.quality_analyzer = QualityAnalyzer()
        self.config_dir = Path(__file__).parent.parent / "config"

        # Load configurations
        self.models_config = self._load_yaml_config("models.yaml")
        self.prompts_config = self._load_yaml_config("prompts.yaml")

        # Available agents
        self.agents = self._initialize_agents()

    def _load_yaml_config(self, filename: str) -> dict[str, Any]:
        """Load YAML configuration file."""
        config_file = self.config_dir / filename
        if not config_file.exists():
            print(f"⚠️  Configuration file not found: {config_file}")
            return {}

        with config_file.open("r") as f:
            return yaml.safe_load(f)

    def _initialize_agents(self) -> dict[str, Any]:
        """Initialize available AI agents."""
        agents = {}

        # Initialize Anthropic agents
        if (
            "anthropic" in self.env_manager.api_keys
            and self.env_manager.api_keys["anthropic"]
        ):
            for model_name, model_config in (
                self.models_config.get("models", {}).get("anthropic", {}).items()
            ):
                full_model_name = f"anthropic.{model_name}"
                agents[full_model_name] = AnthropicAgent(
                    model_config=model_config,
                    api_key=self.env_manager.api_keys["anthropic"],
                )

        # Initialize Gemini agents
        if (
            "google" in self.env_manager.api_keys
            and self.env_manager.api_keys["google"]
        ):
            for model_name, model_config in (
                self.models_config.get("models", {}).get("google", {}).items()
            ):
                full_model_name = f"google.{model_name}"
                agents[full_model_name] = GeminiAgent(
                    model_config=model_config,
                    api_key=self.env_manager.api_keys["google"],
                )

        # Initialize OpenAI agents
        if (
            "openai" in self.env_manager.api_keys
            and self.env_manager.api_keys["openai"]
        ):
            for model_name, model_config in (
                self.models_config.get("models", {}).get("openai", {}).items()
            ):
                full_model_name = f"openai.{model_name}"
                agents[full_model_name] = OpenAIAgent(
                    model_config=model_config,
                    api_key=self.env_manager.api_keys["openai"],
                )

        return agents

    def list_available_models(self) -> list[str]:
        """List all available models."""
        return list(self.agents.keys())

    def list_available_prompts(self) -> list[str]:
        """List all available prompts."""
        return list(self.prompts_config.get("prompts", {}).keys())

    def estimate_run_cost(
        self, model: str, prompt: str, package: str
    ) -> dict[str, Any]:
        """Estimate the cost of a run before executing."""
        if model not in self.agents:
            return {"error": f"Model {model} not available"}

        prompt_template = (
            self.prompts_config.get("prompts", {}).get(prompt, {}).get("template", "")
        )
        estimated_input_length = len(prompt_template) + 500  # Base context
        estimated_output_length = 800  # Conservative estimate

        # Extract base model name for pricing (remove provider prefix)
        base_model = model.split(".", 1)[1] if "." in model else model

        min_cost, max_cost = self.budget_tracker.estimate_cost(
            base_model, estimated_input_length // 4, estimated_output_length // 4
        )

        can_afford, message = self.budget_tracker.check_budget_before_run(max_cost)

        return {
            "model": model,
            "prompt": prompt,
            "package": package,
            "estimated_cost_range": {"min": min_cost, "max": max_cost},
            "can_afford": can_afford,
            "budget_message": message,
            "budget_status": self.budget_tracker.get_budget_status().to_dict(),
        }

    def run_single_test(
        self,
        model: str,
        prompt: str,
        package: str,
        whl_type: str = "standard",
        force: bool = False,
    ) -> dict[str, Any]:
        """Run a single agent test."""
        print(f"\n🚀 Running Test: {model} + {prompt} + {package} ({whl_type})")
        print("=" * 70)

        # Check if result already exists and force flag is not set
        # Use absolute path to ensure results go in the agent framework directory
        script_dir = Path(__file__).parent.parent
        output_dir = script_dir / "results" / model / package / whl_type
        if output_dir.exists() and not force:
            existing_code = output_dir / "generated_client.py"
            existing_error = output_dir / "ERROR.md"
            if existing_code.exists() or existing_error.exists():
                print(f"✅ Result already exists at {output_dir}")
                print("💡 Use --force flag to regenerate")
                return {
                    "skipped": True,
                    "reason": "Result already exists",
                    "existing_path": str(output_dir),
                    "model": model,
                    "prompt": prompt,
                    "package": package,
                    "whl_type": whl_type,
                }

        # Check if model is available
        if model not in self.agents:
            error_msg = f"Model {model} not available. Available: {', '.join(self.agents.keys())}"
            print(f"❌ {error_msg}")
            return {"error": error_msg}

        # Check if prompt exists
        if prompt not in self.prompts_config.get("prompts", {}):
            error_msg = f"Prompt {prompt} not found. Available: {', '.join(self.list_available_prompts())}"
            print(f"❌ {error_msg}")
            return {"error": error_msg}

        # Get the agent and prompt template
        agent = self.agents[model]
        prompt_info = self.prompts_config["prompts"][prompt]
        prompt_template = prompt_info.get("template", "")

        # Prepare package context
        package_context = self._prepare_package_context(package, whl_type, prompt)

        # Estimate cost first
        cost_estimate = self.estimate_run_cost(model, prompt, package)
        if not cost_estimate.get("can_afford", False):
            print(f"❌ Budget check failed: {cost_estimate.get('budget_message')}")
            return cost_estimate

        print(
            f"💰 Estimated cost: ${cost_estimate['estimated_cost_range']['min']:.4f} - ${cost_estimate['estimated_cost_range']['max']:.4f}"
        )
        print(
            f"📊 Budget status: Daily ${cost_estimate['budget_status']['daily_spent']:.2f}/${cost_estimate['budget_status']['daily_limit']:.2f}"
        )

        # Run the generation
        try:
            start_time = time.time()
            result = agent.generate_code(prompt_template, package_context)
            end_time = time.time()

            # Record the cost if successful
            if result.success and result.token_usage:
                base_model = model.split(".")[1] if "." in model else model
                cost_breakdown = self.budget_tracker.calculate_cost(
                    base_model,
                    result.token_usage.get("input_tokens", 0),
                    result.token_usage.get("output_tokens", 0),
                )

                self.budget_tracker.record_transaction(
                    cost_breakdown,
                    {
                        "model": model,
                        "prompt": prompt,
                        "package": package,
                        "whl_type": whl_type,
                        "test_type": "single_run",
                    },
                )

                print(f"💰 Actual cost: ${cost_breakdown.total_cost:.4f}")
                print(
                    f"🔢 Tokens: {result.token_usage.get('input_tokens', 0):,} input, {result.token_usage.get('output_tokens', 0):,} output"
                )

            print(f"⏱️  Execution time: {end_time - start_time:.1f}s")
            print(f"✅ Generation {'successful' if result.success else 'failed'}")

            if result.success:
                # Save the successful result
                output_path = self._save_result(
                    model, prompt, package, whl_type, result
                )
                print(f"💾 Result saved to: {output_path}")
            else:
                # Save the error instead of generating code
                error_path = self._save_error(model, prompt, package, whl_type, result)
                print(f"❌ Error: {result.error_message}")
                print(f"💾 Error details saved to: {error_path}")

            return {
                "success": result.success,
                "model": model,
                "prompt": prompt,
                "package": package,
                "whl_type": whl_type,
                "execution_time": end_time - start_time,
                "token_usage": result.token_usage,
                "cost": cost_breakdown.to_dict()
                if result.success and result.token_usage
                else None,
                "output_path": output_path if result.success else None,
                "error": result.error_message if not result.success else None,
            }

        except Exception as e:
            print(f"❌ Unexpected error: {e}")
            return {"error": str(e)}

    def _prepare_package_context(
        self, package: str, whl_type: str, prompt: str
    ) -> dict[str, Any]:
        """Prepare package context for the agent."""
        is_miri_enhanced = whl_type == "miri"

        # Load WHL file info
        whl_dir = (
            Path("test-packages") / f"{whl_type}-whls"
            if whl_type == "miri"
            else Path("test-packages/standard-whls")
        )
        whl_files = list(whl_dir.glob(f"*{package}*.whl"))

        context = {
            "name": package,
            "is_miri_enhanced": is_miri_enhanced,
            "prompt_name": prompt,
            "whl_files": [str(f) for f in whl_files],
        }

        # Add MIRI metadata if available
        if is_miri_enhanced and whl_files:
            # For now, simulate MIRI metadata - in real implementation,
            # this would extract from the .whl file
            context["miri_metadata"] = {
                "sdk_manifest": {
                    "api_surface": ["main_function", "helper_function"],
                    "capabilities": ["weather_data", "error_handling"],
                },
                "usage_patterns": {"examples": ["basic_usage", "advanced_usage"]},
            }

        return context

    def _save_result(
        self, model: str, prompt: str, package: str, whl_type: str, result: Any
    ) -> Path:
        """Save generation result to file."""
        # Create output directory structure (new format: model/package/whl_type)
        # Use absolute path to ensure results go in the agent framework directory
        script_dir = Path(__file__).parent.parent
        output_dir = script_dir / "results" / model / package / whl_type
        output_dir.mkdir(parents=True, exist_ok=True)

        # Save the generated code
        code_file = output_dir / "generated_client.py"
        with code_file.open("w") as f:
            f.write(result.generated_code)

        # Perform quality analysis
        print("🔍 Analyzing code quality...")
        quality_metrics = self.quality_analyzer.analyze_code(
            result.generated_code, f"{result.package_name}_{whl_type}.py"
        )

        # Save quality analysis
        quality_file = output_dir / "quality_analysis.json"
        quality_data = {
            "overall_score": quality_metrics.overall_score,
            "pylint_score": quality_metrics.pylint_score,
            "complexity_score": quality_metrics.complexity_score,
            "documentation_score": quality_metrics.documentation_score,
            "security_score": quality_metrics.security_score,
            "style_score": quality_metrics.style_score,
            "lines_of_code": quality_metrics.lines_of_code,
            "cyclomatic_complexity": quality_metrics.cyclomatic_complexity,
            "maintainability_index": quality_metrics.maintainability_index,
            "security_issues": quality_metrics.security_issues,
            "style_violations": quality_metrics.style_violations,
            "docstring_coverage": quality_metrics.docstring_coverage,
            "analysis_timestamp": time.time(),
        }

        with quality_file.open("w") as f:
            json.dump(quality_data, f, indent=2)

        print(f"📊 Quality Score: {quality_metrics.overall_score:.1f}/10")
        print(f"   📋 Pylint: {quality_metrics.pylint_score:.1f}/10")
        print(f"   🔧 Complexity: {quality_metrics.complexity_score:.1f}/10")
        print(f"   📚 Documentation: {quality_metrics.documentation_score:.1f}/10")
        print(f"   🔒 Security: {quality_metrics.security_score:.1f}/10")
        print(f"   ✨ Style: {quality_metrics.style_score:.1f}/10")

        # Save metadata (now including quality metrics)
        metadata_file = output_dir / "metadata.json"
        metadata = {
            "model": result.model_name,
            "prompt": result.prompt_name,
            "package": result.package_name,
            "whl_type": whl_type,
            "success": result.success,
            "execution_time_s": result.execution_time_s,
            "token_usage": result.token_usage,
            "metadata": result.metadata,
            "generated_at": time.time(),
            "quality_score": quality_metrics.overall_score,
            "quality_breakdown": {
                "pylint": quality_metrics.pylint_score,
                "complexity": quality_metrics.complexity_score,
                "documentation": quality_metrics.documentation_score,
                "security": quality_metrics.security_score,
                "style": quality_metrics.style_score,
            },
        }

        with metadata_file.open("w") as f:
            json.dump(metadata, f, indent=2)

        return code_file

    def _save_error(
        self, model: str, prompt: str, package: str, whl_type: str, result: Any
    ) -> Path:
        """Save error details instead of generated code."""
        # Create output directory structure (new format: model/package/whl_type)
        # Use absolute path to ensure results go in the agent framework directory
        script_dir = Path(__file__).parent.parent
        output_dir = script_dir / "results" / model / package / whl_type
        output_dir.mkdir(parents=True, exist_ok=True)

        # Save error file instead of generated code
        error_file = output_dir / "ERROR.md"
        error_content = f"""# API Generation Failed

## Error Details
- **Model**: {result.model_name}
- **Prompt**: {result.prompt_name}
- **Package**: {result.package_name}
- **WHL Type**: {whl_type}
- **Error**: {result.error_message}
- **Execution Time**: {result.execution_time_s:.2f}s
- **Timestamp**: {time.strftime("%Y-%m-%d %H:%M:%S")}

## Metadata
```json
{json.dumps(result.metadata, indent=2)}
```

## Resolution
This error indicates the AI model API was not available or failed.
No fallback simulation was used - this is a real API failure.
"""

        with error_file.open("w") as f:
            f.write(error_content)

        # Save metadata
        metadata_file = output_dir / "metadata.json"
        metadata = {
            "model": result.model_name,
            "prompt": result.prompt_name,
            "package": result.package_name,
            "whl_type": whl_type,
            "success": result.success,
            "error_message": result.error_message,
            "execution_time_s": result.execution_time_s,
            "metadata": result.metadata,
            "generated_at": time.time(),
        }

        with metadata_file.open("w") as f:
            json.dump(metadata, f, indent=2)

        return error_file

    def compare_packages(
        self, model: str, prompt: str, package: str, force: bool = False
    ) -> dict[str, Any]:
        """Compare standard vs MIRI-enhanced package generation."""
        print(f"\n🔄 Comparing Standard vs MIRI for {package}")
        print("=" * 70)

        results = {}

        # Test standard version
        print("\n📦 Testing Standard Package...")
        standard_result = self.run_single_test(
            model, prompt, package, "standard", force
        )
        results["standard"] = standard_result

        # Test MIRI version
        print("\n🔮 Testing MIRI-Enhanced Package...")
        miri_result = self.run_single_test(model, prompt, package, "miri", force)
        results["miri"] = miri_result

        # Generate comparison
        if standard_result.get("success") and miri_result.get("success"):
            standard_lines = (
                len(standard_result.get("output_path", Path()).read_text().splitlines())
                if standard_result.get("output_path")
                else 0
            )
            miri_lines = (
                len(miri_result.get("output_path", Path()).read_text().splitlines())
                if miri_result.get("output_path")
                else 0
            )

            comparison = {
                "lines_of_code": {
                    "standard": standard_lines,
                    "miri": miri_lines,
                    "difference": miri_lines - standard_lines,
                },
                "execution_time": {
                    "standard": standard_result.get("execution_time", 0),
                    "miri": miri_result.get("execution_time", 0),
                },
                "costs": {
                    "standard": standard_result.get("cost", {}).get("total_cost", 0)
                    if standard_result.get("cost")
                    else 0,
                    "miri": miri_result.get("cost", {}).get("total_cost", 0)
                    if miri_result.get("cost")
                    else 0,
                },
            }

            results["comparison"] = comparison

            print("\n📊 Comparison Results:")
            print(
                f"   Lines of code: Standard {standard_lines}, MIRI {miri_lines} (+{miri_lines - standard_lines})"
            )
            print(
                f"   Total cost: ${comparison['costs']['standard'] + comparison['costs']['miri']:.4f}"
            )

        return results


def main() -> None:
    """Main CLI entry point."""
    if len(sys.argv) < 2:
        print("Usage: python real_agent_tester.py <command> [args...]")
        print("\nCommands:")
        print("  status                           - Show environment and budget status")
        print("  models                          - List available models")
        print("  prompts                         - List available prompts")
        print("  estimate <model> <prompt> <pkg> - Estimate cost for a run")
        print(
            "  run <model> <prompt> <pkg> [type] [--force] - Run single test (type: standard|miri)"
        )
        print("  compare <model> <prompt> <pkg> [--force]  - Compare standard vs MIRI")
        print("\nExamples:")
        print(
            "  python real_agent_tester.py run anthropic.claude-3.5-sonnet prompt-1-basic-client weather_api_service"
        )
        print(
            "  python real_agent_tester.py compare google.gemini-1.5-pro prompt-2-comprehensive saas_app_service"
        )
        return

    tester = RealAgentTester()
    command = sys.argv[1]

    if command == "status":
        print("🔧 Environment Status:")
        tester.env_manager.print_status()
        print("\n💰 Budget Status:")
        from cli.budget_cli import show_budget_status

        show_budget_status()

    elif command == "models":
        models = tester.list_available_models()
        print(f"\n🤖 Available Models ({len(models)}):")
        for model in models:
            print(f"   {model}")

    elif command == "prompts":
        prompts = tester.list_available_prompts()
        print(f"\n📝 Available Prompts ({len(prompts)}):")
        for prompt in prompts:
            info = tester.prompts_config["prompts"][prompt]
            print(f"   {prompt}: {info.get('name', 'No name')}")

    elif command == "estimate" and len(sys.argv) >= 5:
        model, prompt, package = sys.argv[2], sys.argv[3], sys.argv[4]
        estimate = tester.estimate_run_cost(model, prompt, package)
        print("\n💡 Cost Estimate:")
        print(json.dumps(estimate, indent=2))

    elif command == "run" and len(sys.argv) >= 5:
        model, prompt, package = sys.argv[2], sys.argv[3], sys.argv[4]
        whl_type = (
            sys.argv[5]
            if len(sys.argv) > 5 and not sys.argv[5].startswith("--")
            else "standard"
        )
        force = "--force" in sys.argv
        tester.run_single_test(model, prompt, package, whl_type, force)

    elif command == "compare" and len(sys.argv) >= 5:
        model, prompt, package = sys.argv[2], sys.argv[3], sys.argv[4]
        force = "--force" in sys.argv
        tester.compare_packages(model, prompt, package, force)

    else:
        print(f"❌ Invalid command or missing arguments: {' '.join(sys.argv[1:])}")


if __name__ == "__main__":
    main()
