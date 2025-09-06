"""OpenAPI specification generator for MIRI packages.

This module provides utilities to generate, validate, and integrate
OpenAPI specifications with MIRI metadata.
"""

import json
import sys
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field


class OpenAPIValidation(BaseModel):
    """OpenAPI specification validation result."""

    is_valid: bool = Field(..., description="Whether the spec is valid")
    completeness_score: float = Field(
        ..., ge=0, le=100, description="Completeness score (0-100)"
    )
    issues: List[str] = Field(default_factory=list, description="Validation issues")
    suggestions: List[str] = Field(
        default_factory=list, description="Improvement suggestions"
    )

    # Quality metrics
    has_info: bool = Field(..., description="Has complete info section")
    has_servers: bool = Field(..., description="Has server definitions")
    has_paths: bool = Field(..., description="Has API paths defined")
    has_components: bool = Field(..., description="Has reusable components")
    has_security: bool = Field(..., description="Has security definitions")
    has_examples: bool = Field(..., description="Has request/response examples")

    # Counts
    endpoint_count: int = Field(..., ge=0, description="Number of API endpoints")
    schema_count: int = Field(..., ge=0, description="Number of schema definitions")
    security_scheme_count: int = Field(
        ..., ge=0, description="Number of security schemes"
    )


class OpenAPIGenerator:
    """Generate and validate OpenAPI specifications for MIRI packages."""

    @classmethod
    def extract_openapi_from_fastapi(cls, app_module_path: str) -> Dict[str, Any]:
        """Extract OpenAPI specification from a FastAPI application.

        Args:
            app_module_path: Python module path to FastAPI app (e.g., 'weather_api.api:app')

        Returns:
            OpenAPI specification as dictionary

        Raises:
            ImportError: If the module or app cannot be imported
            AttributeError: If the app is not a FastAPI instance
        """
        # Parse module path
        if ":" not in app_module_path:
            raise ValueError("app_module_path must be in format 'module.path:app_name'")

        module_path, app_name = app_module_path.split(":", 1)

        # Import the module and get the app
        try:
            # Add current directory to Python path for imports
            if str(Path.cwd()) not in sys.path:
                sys.path.insert(0, str(Path.cwd()))

            module = __import__(module_path, fromlist=[app_name])
            app = getattr(module, app_name)

            # Verify it's a FastAPI app
            if not hasattr(app, "openapi"):
                raise AttributeError(f"{app_name} is not a FastAPI application")

            # Generate OpenAPI spec
            return app.openapi()

        except ImportError as e:
            raise ImportError(f"Could not import {module_path}: {e}")
        except AttributeError as e:
            raise AttributeError(f"Could not get {app_name} from {module_path}: {e}")

    @classmethod
    def save_openapi_spec(
        cls, spec: Dict[str, Any], output_dir: Path, formats: List[str] = None
    ) -> List[Path]:
        """Save OpenAPI specification in multiple formats.

        Args:
            spec: OpenAPI specification dictionary
            output_dir: Directory to save files
            formats: List of formats to save ('json', 'yaml'). Defaults to ['json']

        Returns:
            List of paths to saved files
        """
        if formats is None:
            formats = ["json"]

        output_dir.mkdir(parents=True, exist_ok=True)
        saved_files = []

        # Save JSON format
        if "json" in formats:
            json_path = output_dir / "openapi.json"
            with json_path.open("w") as f:
                json.dump(spec, f, indent=2, ensure_ascii=False)
            saved_files.append(json_path)

        # Save YAML format (if yaml library available)
        if "yaml" in formats:
            try:
                import yaml

                yaml_path = output_dir / "openapi.yaml"
                with yaml_path.open("w") as f:
                    yaml.dump(spec, f, default_flow_style=False, allow_unicode=True)
                saved_files.append(yaml_path)
            except ImportError:
                print("Warning: PyYAML not available, skipping YAML output")

        return saved_files

    @classmethod
    def validate_openapi_completeness(cls, spec: Dict[str, Any]) -> OpenAPIValidation:
        """Validate OpenAPI specification completeness and quality.

        Args:
            spec: OpenAPI specification dictionary

        Returns:
            Validation result with completeness metrics
        """
        issues = []
        suggestions = []

        # Check required sections
        has_info = "info" in spec and isinstance(spec["info"], dict)
        has_servers = (
            "servers" in spec
            and isinstance(spec["servers"], list)
            and len(spec["servers"]) > 0
        )
        has_paths = (
            "paths" in spec
            and isinstance(spec["paths"], dict)
            and len(spec["paths"]) > 0
        )
        has_components = "components" in spec and isinstance(spec["components"], dict)
        has_security = "security" in spec or (
            has_components and "securitySchemes" in spec["components"]
        )

        # Count elements
        endpoint_count = len(spec.get("paths", {}))
        schema_count = len(spec.get("components", {}).get("schemas", {}))
        security_scheme_count = len(
            spec.get("components", {}).get("securitySchemes", {})
        )

        # Check for examples
        has_examples = cls._check_for_examples(spec)

        # Validate info section
        if not has_info:
            issues.append("Missing 'info' section")
        else:
            info = spec["info"]
            if "title" not in info:
                issues.append("Missing title in info section")
            if "version" not in info:
                issues.append("Missing version in info section")
            if "description" not in info or len(info["description"].strip()) < 50:
                suggestions.append(
                    "Add a more detailed description (at least 50 characters)"
                )

        # Validate servers
        if not has_servers:
            suggestions.append("Add server definitions for better API documentation")

        # Validate paths
        if not has_paths:
            issues.append("No API paths defined")
        elif endpoint_count < 2:
            suggestions.append("Consider adding more endpoints for a complete API")

        # Validate components
        if not has_components:
            suggestions.append(
                "Add reusable components (schemas, responses, parameters)"
            )
        elif schema_count == 0:
            suggestions.append("Define schemas in components for better type safety")

        # Validate security
        if not has_security and endpoint_count > 0:
            suggestions.append("Consider adding security schemes for production APIs")

        # Check for examples
        if not has_examples:
            suggestions.append(
                "Add request/response examples for better developer experience"
            )

        # Calculate completeness score
        score_components = [
            (has_info, 20),
            (has_servers, 10),
            (has_paths, 30),
            (has_components, 15),
            (has_security, 10),
            (has_examples, 15),
        ]

        score = sum(weight for condition, weight in score_components if condition)

        return OpenAPIValidation(
            is_valid=len(issues) == 0,
            completeness_score=score,
            issues=issues,
            suggestions=suggestions,
            has_info=has_info,
            has_servers=has_servers,
            has_paths=has_paths,
            has_components=has_components,
            has_security=has_security,
            has_examples=has_examples,
            endpoint_count=endpoint_count,
            schema_count=schema_count,
            security_scheme_count=security_scheme_count,
        )

    @classmethod
    def _check_for_examples(cls, spec: Dict[str, Any]) -> bool:
        """Check if the OpenAPI spec contains examples."""
        # Check for examples in paths
        paths = spec.get("paths", {})
        for path_data in paths.values():
            for method_data in path_data.values():
                if isinstance(method_data, dict):
                    # Check request body examples
                    if "requestBody" in method_data:
                        request_body = method_data["requestBody"]
                        if cls._has_examples_in_content(
                            request_body.get("content", {})
                        ):
                            return True

                    # Check response examples
                    responses = method_data.get("responses", {})
                    for response_data in responses.values():
                        if isinstance(response_data, dict):
                            if cls._has_examples_in_content(
                                response_data.get("content", {})
                            ):
                                return True

        # Check for examples in components
        components = spec.get("components", {})
        schemas = components.get("schemas", {})
        for schema in schemas.values():
            if isinstance(schema, dict) and "example" in schema:
                return True

        return False

    @classmethod
    def _has_examples_in_content(cls, content: Dict[str, Any]) -> bool:
        """Check if content section has examples."""
        for media_type_data in content.values():
            if isinstance(media_type_data, dict):
                if "example" in media_type_data or "examples" in media_type_data:
                    return True
                schema = media_type_data.get("schema", {})
                if isinstance(schema, dict) and "example" in schema:
                    return True
        return False

    @classmethod
    def integrate_with_miri_metadata(
        cls, spec: Dict[str, Any], miri_metadata: Optional[Dict[str, Any]] = None
    ) -> Dict[str, Any]:
        """Integrate OpenAPI spec with MIRI metadata.

        Args:
            spec: OpenAPI specification
            miri_metadata: Existing MIRI metadata to enhance

        Returns:
            Enhanced MIRI metadata with OpenAPI integration
        """
        if miri_metadata is None:
            miri_metadata = {}

        # Add OpenAPI specification info
        api_spec_info = {
            "openapi_version": spec.get("openapi", "3.0.0"),
            "spec_file": "openapi.json",
            "endpoints_count": len(spec.get("paths", {})),
            "has_security": "security" in spec
            or "securitySchemes" in spec.get("components", {}),
            "has_examples": cls._check_for_examples(spec),
            "generated_at": datetime.now().isoformat(),
        }

        # Extract authentication schemes
        components = spec.get("components", {})
        security_schemes = components.get("securitySchemes", {})
        if security_schemes:
            auth_schemes = []
            for scheme_name, scheme_data in security_schemes.items():
                if isinstance(scheme_data, dict):
                    scheme_type = scheme_data.get("type", "unknown")
                    auth_schemes.append(f"{scheme_type}:{scheme_name}")
            api_spec_info["auth_schemes"] = auth_schemes

        # Add to MIRI metadata
        if "api_specification" not in miri_metadata:
            miri_metadata["api_specification"] = {}

        miri_metadata["api_specification"].update(api_spec_info)

        return miri_metadata

    @classmethod
    def generate_for_package(
        cls, package_path: Path, app_module_path: str, output_formats: List[str] = None
    ) -> Dict[str, Any]:
        """Generate complete OpenAPI documentation for a package.

        Args:
            package_path: Path to the package directory
            app_module_path: Module path to FastAPI app
            output_formats: Formats to save ('json', 'yaml')

        Returns:
            Dictionary with generation results
        """
        if output_formats is None:
            output_formats = ["json"]

        results = {
            "success": False,
            "spec": None,
            "validation": None,
            "saved_files": [],
            "error": None,
        }

        try:
            # Extract OpenAPI spec
            spec = cls.extract_openapi_from_fastapi(app_module_path)
            results["spec"] = spec

            # Validate completeness
            validation = cls.validate_openapi_completeness(spec)
            results["validation"] = validation

            # Save files
            output_dir = package_path / "docs" / "api"
            saved_files = cls.save_openapi_spec(spec, output_dir, output_formats)
            results["saved_files"] = saved_files

            # Update MIRI metadata if it exists
            miri_dir = package_path / "miri-metadata"
            if miri_dir.exists():
                manifest_file = miri_dir / "sdk-manifest.json"
                if manifest_file.exists():
                    try:
                        with manifest_file.open() as f:
                            manifest = json.load(f)

                        # Integrate OpenAPI info
                        manifest = cls.integrate_with_miri_metadata(spec, manifest)

                        with manifest_file.open("w") as f:
                            json.dump(manifest, f, indent=2)

                    except (OSError, json.JSONDecodeError) as e:
                        print(f"Warning: Could not update MIRI manifest: {e}")

            results["success"] = True

        except Exception as e:
            results["error"] = str(e)

        return results


def generate_openapi_for_service(service_path: Path, app_module: str) -> bool:
    """Convenience function to generate OpenAPI for a service.

    Args:
        service_path: Path to service directory
        app_module: Module path to FastAPI app

    Returns:
        True if successful, False otherwise
    """
    generator = OpenAPIGenerator()
    results = generator.generate_for_package(service_path, app_module, ["json", "yaml"])

    if results["success"]:
        validation = results["validation"]
        print("✅ OpenAPI generated successfully!")
        print(f"   Completeness: {validation.completeness_score:.1f}/100")
        print(f"   Endpoints: {validation.endpoint_count}")
        print(f"   Schemas: {validation.schema_count}")
        print(f"   Files: {[f.name for f in results['saved_files']]}")

        if validation.issues:
            print(f"   Issues: {len(validation.issues)}")
            for issue in validation.issues:
                print(f"     - {issue}")

        if validation.suggestions:
            print(f"   Suggestions: {len(validation.suggestions)}")
            for suggestion in validation.suggestions[:3]:  # Show first 3
                print(f"     - {suggestion}")

        return True
    else:
        print(f"❌ OpenAPI generation failed: {results['error']}")
        return False
