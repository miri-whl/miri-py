"""
SDK manifest builder for MIRI Standard

Builds sdk-manifest.json files from analyzed source code.
"""

from datetime import datetime
from typing import Any, Dict, List, Optional, Union

from ..core.models import PackageInfo


class ManifestBuilder:
    """Build SDK manifest from analyzed source code."""

    def __init__(self) -> None:
        """Initialize manifest builder."""
        pass

    def build_manifest(
        self,
        package_info: Union[PackageInfo, Dict[str, Any]],
        api_index: Dict[str, Any],
        include_complexity: bool = True,
    ) -> Dict[str, Any]:
        """Build complete SDK manifest.

        Args:
            package_info: Package information (name, version, etc.)
            api_index: Analyzed API structure
            include_complexity: Include complexity analysis

        Returns:
            Complete SDK manifest
        """
        # Convert PackageInfo to dict if needed
        if isinstance(package_info, PackageInfo):
            pkg_dict = package_info.model_dump()
        else:
            pkg_dict = package_info

        manifest = {
            "$schema": "https://miri-standard.org/schemas/sdk-manifest-v1.json",
            "sdk_version": pkg_dict.get("version", "unknown"),
            "generated_at": datetime.now().isoformat(),
            "miri_version": "1.0",
            "quick_reference": self._build_quick_reference(api_index),
            "api_index": api_index,
            "error_handling": self._build_error_handling(api_index),
            "configuration": self._build_configuration(pkg_dict),
        }

        return manifest

    def _build_quick_reference(self, api_index: Dict[str, Any]) -> Dict[str, Any]:
        """Build quick reference section."""
        quick_ref: Dict[str, Any] = {
            "primary_classes": [],
            "key_methods": [],
            "common_imports": [],
            "typical_workflow": [],
        }

        # Extract primary classes (classes with most methods)
        class_items = [
            (name, info)
            for name, info in api_index.items()
            if info.get("type") == "class"
        ]

        # Sort by method count
        class_items.sort(key=lambda x: len(x[1].get("methods", {})), reverse=True)

        # Take top 3 classes
        quick_ref["primary_classes"] = [name for name, _ in class_items[:3]]

        # Extract key methods from primary classes
        for class_name, class_info in class_items[:3]:
            methods = class_info.get("methods", {})
            public_methods = [
                name
                for name in methods.keys()
                if not name.startswith("_") or name == "__init__"
            ]
            quick_ref["key_methods"].extend(
                public_methods[:3]
            )  # Top 3 methods per class

        # Generate common imports
        package_name = self._infer_package_name(api_index)
        if package_name:
            for class_name in quick_ref["primary_classes"]:
                quick_ref["common_imports"].append(
                    f"from {package_name} import {class_name}"
                )

        # Generate typical workflow (simplified)
        if quick_ref["primary_classes"]:
            main_class = quick_ref["primary_classes"][0]
            quick_ref["typical_workflow"] = [
                f"# Initialize {main_class}",
                f"client = {main_class}()",
                "# Use the client",
                "result = client.method()",
                "# Process result",
                "print(result)",
            ]

        return quick_ref

    def _build_error_handling(self, api_index: Dict[str, Any]) -> Dict[str, Any]:
        """Build error handling section."""
        error_handling = {}

        # Look for exception classes in API index
        for name, info in api_index.items():
            if info.get("type") == "class" and "error" in name.lower():
                error_handling[name] = {
                    "when": f"When using {name.replace('Error', '').lower()} functionality",
                    "common_causes": [
                        "Invalid input",
                        "Network issues",
                        "Configuration error",
                    ],
                    "solutions": [
                        "Check input parameters",
                        "Verify connectivity",
                        "Review configuration",
                    ],
                }

        # Add common generic errors if no specific ones found
        if not error_handling:
            error_handling["ValueError"] = {
                "when": "Invalid parameter values provided",
                "common_causes": ["Wrong parameter type", "Out of range values"],
                "solutions": ["Check parameter documentation", "Validate input values"],
            }

        return error_handling

    def _build_configuration(self, package_info: Dict[str, Any]) -> Dict[str, Any]:
        """Build configuration section."""
        config: Dict[str, Any] = {"environment_variables": {}, "config_files": {}}

        # Infer common environment variables from package name
        package_name = package_info.get("name", "package")
        env_prefix = package_name.upper().replace("-", "_")

        config["environment_variables"] = {
            f"{env_prefix}_API_KEY": "API key for authentication",
            f"{env_prefix}_BASE_URL": "Base URL for API endpoints",
            f"{env_prefix}_TIMEOUT": "Request timeout in seconds",
        }

        config["config_files"] = {
            "config.yaml": "YAML configuration file",
            ".env": "Environment variables file",
        }

        return config

    def _infer_package_name(self, api_index: Dict[str, Any]) -> Optional[str]:
        """Infer package name from API structure."""
        # Look at file paths in API index to infer package name
        for info in api_index.values():
            file_path = info.get("file", "")
            if file_path:
                # Extract first directory component
                parts = file_path.split("/")
                if parts and parts[0]:
                    return str(parts[0])

        return None
