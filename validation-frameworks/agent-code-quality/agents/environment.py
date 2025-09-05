"""Environment and dependency management for agent testing."""

import os
import sys
from pathlib import Path
from typing import Any, Optional

from dotenv import load_dotenv

# Load environment variables
load_dotenv(dotenv_path=Path(__file__).parent.parent / ".env")


class EnvironmentManager:
    """Manages environment variables and API availability."""

    def __init__(self) -> None:
        """Initialize environment manager."""
        self.api_keys = self._load_api_keys()
        self.config = self._load_config()
        self.available_models = self._check_model_availability()

    def _load_api_keys(self) -> dict[str, Optional[str]]:
        """Load API keys from environment."""
        return {
            "anthropic": os.getenv("ANTHROPIC_API_KEY"),
            "openai": os.getenv("OPENAI_API_KEY"),
            "google": os.getenv("GOOGLE_API_KEY"),
            "xai": os.getenv("XAI_API_KEY"),
        }

    def _load_config(self) -> dict[str, Any]:
        """Load configuration from environment."""
        return {
            "daily_budget_limit": float(os.getenv("DAILY_BUDGET_LIMIT", "10.00")),
            "monthly_budget_limit": float(os.getenv("MONTHLY_BUDGET_LIMIT", "100.00")),
            "cost_per_run_alert": float(os.getenv("COST_PER_RUN_ALERT", "5.00")),
            "enable_budget_tracking": os.getenv(
                "ENABLE_BUDGET_TRACKING", "true"
            ).lower()
            == "true",
            "default_model": os.getenv("DEFAULT_MODEL", "claude-3.5-sonnet"),
            "max_tokens": int(os.getenv("MAX_TOKENS_PER_REQUEST", "4096")),
            "temperature": float(os.getenv("TEMPERATURE", "0.1")),
            "timeout": int(os.getenv("TIMEOUT_SECONDS", "60")),
            "dry_run": os.getenv("DRY_RUN_MODE", "false").lower() == "true",
            "log_level": os.getenv("LOG_LEVEL", "INFO"),
        }

    def _check_model_availability(self) -> dict[str, dict[str, Any]]:
        """Check which model providers are available."""
        available = {}

        # Check Anthropic
        try:
            import anthropic

            available["anthropic"] = {
                "sdk_available": True,
                "api_key_available": bool(self.api_keys["anthropic"]),
                "python_version_ok": sys.version_info >= (3, 8),
                "models": ["claude-3.5-sonnet", "claude-3.5-haiku", "claude-3-opus"],
            }
        except ImportError:
            available["anthropic"] = {
                "sdk_available": False,
                "api_key_available": bool(self.api_keys["anthropic"]),
                "python_version_ok": True,
                "models": [],
                "install_command": "poetry add anthropic",
            }

        # Check OpenAI
        try:
            import openai

            available["openai"] = {
                "sdk_available": True,
                "api_key_available": bool(self.api_keys["openai"]),
                "python_version_ok": sys.version_info >= (3, 8),
                "models": ["gpt-4", "gpt-4o", "gpt-4o-mini", "o1-mini"],
            }
        except ImportError:
            available["openai"] = {
                "sdk_available": False,
                "api_key_available": bool(self.api_keys["openai"]),
                "python_version_ok": True,
                "models": [],
                "install_command": "poetry add openai",
            }

        # Check Google (Gemini) - requires Python 3.9+
        try:
            import google.generativeai

            available["google"] = {
                "sdk_available": True,
                "api_key_available": bool(self.api_keys["google"]),
                "python_version_ok": sys.version_info >= (3, 9),
                "models": ["gemini-1.5-pro", "gemini-2.0-flash"]
                if sys.version_info >= (3, 9)
                else [],
                "python_requirement": ">=3.9",
            }
        except ImportError:
            available["google"] = {
                "sdk_available": False,
                "api_key_available": bool(self.api_keys["google"]),
                "python_version_ok": sys.version_info >= (3, 9),
                "models": [],
                "install_command": "poetry add google-generativeai",
                "python_requirement": ">=3.9",
            }

        # Check xAI (Grok) - usually via OpenAI-compatible API
        available["xai"] = {
            "sdk_available": True,  # Can use OpenAI SDK
            "api_key_available": bool(self.api_keys["xai"]),
            "python_version_ok": True,
            "models": ["grok-2"],
            "note": "Uses OpenAI-compatible API",
        }

        return available

    def get_available_models(self) -> dict[str, list]:
        """Get list of available models by provider."""
        models = {}
        for provider, info in self.available_models.items():
            if (
                info.get("sdk_available", False)
                and info.get("api_key_available", False)
                and info.get("python_version_ok", True)
            ):
                models[provider] = info.get("models", [])
        return models

    def print_status(self) -> None:
        """Print current environment status."""
        print("🔧 Agent Testing Environment Status")
        print("=" * 50)

        # API Keys
        print("\n📋 API Keys:")
        for provider, key in self.api_keys.items():
            status = "✅" if key else "❌"
            masked_key = (
                f"{key[:10]}...{key[-4:]}" if key and len(key) > 14 else "Not set"
            )
            print(f"  {status} {provider.capitalize()}: {masked_key}")

        # Model Availability
        print("\n🤖 Model Availability:")
        for provider, info in self.available_models.items():
            sdk_ok = "✅" if info.get("sdk_available") else "❌"
            key_ok = "✅" if info.get("api_key_available") else "❌"
            py_ok = "✅" if info.get("python_version_ok") else "❌"

            print(f"  {provider.capitalize()}:")
            print(f"    SDK: {sdk_ok}  API Key: {key_ok}  Python Version: {py_ok}")

            if info.get("models"):
                print(f"    Available models: {', '.join(info['models'])}")
            else:
                if not info.get("sdk_available"):
                    print(f"    Install: {info.get('install_command', 'N/A')}")
                if not info.get("python_version_ok"):
                    print(
                        f"    Requires: Python {info.get('python_requirement', 'N/A')}"
                    )

        # Budget Configuration
        print("\n💰 Budget Configuration:")
        print(f"  Daily limit: ${self.config['daily_budget_limit']:.2f}")
        print(f"  Monthly limit: ${self.config['monthly_budget_limit']:.2f}")
        print(f"  Alert threshold: ${self.config['cost_per_run_alert']:.2f}")
        print(
            f"  Tracking enabled: "
            f"{'✅' if self.config['enable_budget_tracking'] else '❌'}"
        )
        print(f"  Dry run mode: {'✅' if self.config['dry_run'] else '❌'}")

        # Available Models Summary
        available_models = self.get_available_models()
        if available_models:
            print("\n🚀 Ready to test with:")
            for provider, models in available_models.items():
                print(f"  {provider.capitalize()}: {', '.join(models)}")
        else:
            print("\n⚠️  No models ready for testing. Check API keys and dependencies.")


# Global environment manager
_env_manager = None


def get_env_manager() -> EnvironmentManager:
    """Get the global environment manager instance."""
    global _env_manager
    if _env_manager is None:
        _env_manager = EnvironmentManager()
    return _env_manager
