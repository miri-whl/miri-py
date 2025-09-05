"""Test script to demonstrate all Claude model variants."""

import sys
from pathlib import Path

# Add parent directory to path for imports
sys.path.append(str(Path(__file__).parent.parent))

from cli.real_agent_tester import RealAgentTester


def test_all_claude_models():
    """Test all available Claude models with a simple prompt."""
    print("🧪 Testing All Claude Models")
    print("=" * 60)

    tester = RealAgentTester()

    # Get all Claude models
    claude_models = [
        model
        for model in tester.list_available_models()
        if model.startswith("anthropic.claude")
    ]

    if not claude_models:
        print("❌ No Claude models available. Check your API key in .env")
        return

    print(f"📋 Found {len(claude_models)} Claude models:")
    for model in claude_models:
        model_short = model.replace("anthropic.", "")
        model_config = tester.models_config["models"]["anthropic"][model_short]
        print(
            f"   • {model_short}: {model_config.get('description', 'No description')}"
        )
        print(
            f"     Cost: ${model_config.get('cost_per_1k_input', 0):.5f} input, ${model_config.get('cost_per_1k_output', 0):.5f} output per 1K tokens"
        )

    # Test cost estimation for each model
    print("\n💰 Cost Estimates for Basic Weather API Client:")
    print("-" * 60)

    for model in claude_models:
        model_short = model.replace("anthropic.", "")
        estimate = tester.estimate_run_cost(
            model, "prompt-1-basic-client", "weather_api_service"
        )

        if "error" not in estimate:
            cost_range = estimate["estimated_cost_range"]
            print(
                f"   {model_short:20} ${cost_range['min']:.4f} - ${cost_range['max']:.4f}"
            )
        else:
            print(f"   {model_short:20} ERROR: {estimate['error']}")

    # Demonstrate the cost difference between models
    print("\n📊 Model Comparison (same prompt, different costs):")
    print("-" * 60)

    cheapest_model = "anthropic.claude-3.5-haiku"  # Haiku is cheapest
    most_powerful = "anthropic.claude-3-opus"  # Opus is most expensive but most capable
    balanced = "anthropic.claude-3.5-sonnet"  # Sonnet is balanced

    models_to_compare = [
        (cheapest_model, "Cheapest (Haiku 3.5)"),
        (balanced, "Balanced (Sonnet 3.5)"),
        (most_powerful, "Most Powerful (Opus)"),
    ]

    for model, description in models_to_compare:
        if model in claude_models:
            estimate = tester.estimate_run_cost(
                model, "prompt-1-basic-client", "weather_api_service"
            )
            if "error" not in estimate:
                cost_range = estimate["estimated_cost_range"]
                print(
                    f"   {description:20} ${cost_range['min']:.4f} - ${cost_range['max']:.4f}"
                )

    print("\n🚀 Ready to run tests with any of these models:")
    print("   Examples:")
    for model in claude_models[:3]:  # Show first 3 as examples
        model_short = model.replace("anthropic.", "")
        print(
            f"   poetry run python cli/real_agent_tester.py run {model} prompt-1-basic-client weather_api_service"
        )

    print("\n💡 To compare MIRI vs Standard across models:")
    print(
        "   poetry run python cli/real_agent_tester.py compare <model> prompt-2-comprehensive saas_app_service"
    )


if __name__ == "__main__":
    test_all_claude_models()
