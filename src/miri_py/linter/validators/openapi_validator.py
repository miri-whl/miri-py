"""OpenAPI specification validator for MIRI packages.

This module validates OpenAPI specifications for completeness, security,
and MIRI compliance requirements.
"""

import json
from pathlib import Path
from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field

from ..models.results import ValidationResult
from .base import BaseValidator


class OpenAPIValidationResult(ValidationResult):
    """Results from OpenAPI specification validation."""

    spec_file: Optional[Path] = Field(
        None, description="Path to OpenAPI specification file"
    )
    openapi_version: Optional[str] = Field(
        None, description="OpenAPI specification version"
    )
    endpoint_count: int = Field(0, ge=0, description="Number of API endpoints")
    schema_count: int = Field(0, ge=0, description="Number of schema definitions")
    has_security: bool = Field(False, description="Has security schemes defined")
    has_examples: bool = Field(False, description="Has request/response examples")
    has_error_responses: bool = Field(
        False, description="Has comprehensive error responses"
    )
    completeness_score: float = Field(
        0.0, ge=0, le=100, description="Specification completeness score"
    )

    # Security analysis
    auth_schemes: List[str] = Field(
        default_factory=list, description="Detected authentication schemes"
    )
    security_issues: List[str] = Field(
        default_factory=list, description="Security-related issues"
    )

    # Error handling analysis
    error_response_coverage: float = Field(
        0.0, ge=0, le=100, description="Error response coverage percentage"
    )
    documented_status_codes: List[int] = Field(
        default_factory=list, description="Documented HTTP status codes"
    )


class OpenAPIValidator(BaseValidator):
    """Validator for OpenAPI specifications in MIRI packages."""

    def __init__(self):
        """Initialize the OpenAPI validator."""
        super().__init__()
        self.name = "OpenAPI Validator"
        self.version = "0.2.0"

    def validate(
        self, package_path: Path, package_info: Any
    ) -> OpenAPIValidationResult:
        """Validate OpenAPI specifications in the package.

        Args:
            package_path: Path to the package directory
            package_info: Package information

        Returns:
            OpenAPIValidationResult with validation results
        """
        result = OpenAPIValidationResult(
            is_valid=True,
            score=0.0,
            package_name=getattr(package_info, "name", "unknown"),
            package_version=getattr(package_info, "version", "unknown"),
            package_type=getattr(package_info, "package_type", "unknown"),
            validation_layer="openapi_specification",
        )

        # Find OpenAPI specification files
        spec_file = self._find_openapi_spec(package_path)
        if not spec_file:
            result.add_error("No OpenAPI specification found")
            result.add_suggestion(
                "Add OpenAPI specification file (openapi.json or openapi.yaml)"
            )
            result.score = 0.0
            result.is_valid = False
            return result

        result.spec_file = spec_file

        try:
            # Load and validate OpenAPI specification
            spec = self._load_openapi_spec(spec_file)
            if not spec:
                result.add_error(
                    f"Could not load OpenAPI specification from {spec_file}"
                )
                result.score = 0.0
                result.is_valid = False
                return result

            # Validate specification content
            self._validate_spec_content(spec, result)
            self._validate_security_schemes(spec, result)
            self._validate_error_responses(spec, result)
            self._calculate_completeness_score(spec, result)

            # Set overall score based on completeness and issues
            if result.errors:
                result.score = max(
                    0.0, result.completeness_score - len(result.errors) * 10
                )
                result.is_valid = False
            else:
                result.score = result.completeness_score
                result.is_valid = (
                    result.score >= 70.0
                )  # Threshold for valid OpenAPI spec

        except Exception as e:
            result.add_error(f"Error validating OpenAPI specification: {e}")
            result.score = 0.0
            result.is_valid = False

        return result

    def _find_openapi_spec(self, package_path: Path) -> Optional[Path]:
        """Find OpenAPI specification file in the package.

        Args:
            package_path: Path to search for OpenAPI specs

        Returns:
            Path to OpenAPI specification file or None
        """
        # Common OpenAPI file locations
        spec_patterns = [
            "docs/api/openapi.json",
            "docs/api/openapi.yaml",
            "openapi.json",
            "openapi.yaml",
            "api-spec.json",
            "swagger.json",
            "docs/openapi.json",
            "api/openapi.json",
        ]

        for pattern in spec_patterns:
            spec_file = package_path / pattern
            if spec_file.exists():
                return spec_file

        return None

    def _load_openapi_spec(self, spec_file: Path) -> Optional[Dict[str, Any]]:
        """Load OpenAPI specification from file.

        Args:
            spec_file: Path to OpenAPI specification file

        Returns:
            OpenAPI specification dictionary or None
        """
        try:
            if spec_file.suffix.lower() == ".json":
                with spec_file.open() as f:
                    return json.load(f)
            elif spec_file.suffix.lower() in [".yaml", ".yml"]:
                try:
                    import yaml

                    with spec_file.open() as f:
                        return yaml.safe_load(f)
                except ImportError:
                    return None
        except Exception:
            return None

        return None

    def _validate_spec_content(
        self, spec: Dict[str, Any], result: OpenAPIValidationResult
    ) -> None:
        """Validate basic OpenAPI specification content.

        Args:
            spec: OpenAPI specification dictionary
            result: Validation result to update
        """
        # Check OpenAPI version
        openapi_version = spec.get("openapi", "")
        result.openapi_version = openapi_version

        if not openapi_version:
            result.add_error("Missing OpenAPI version")
        elif not openapi_version.startswith("3."):
            result.add_warning(f"OpenAPI version {openapi_version} is not v3.x")

        # Check info section
        info = spec.get("info", {})
        if not info:
            result.add_error("Missing info section")
        else:
            if not info.get("title"):
                result.add_error("Missing title in info section")
            if not info.get("version"):
                result.add_error("Missing version in info section")
            if (
                not info.get("description")
                or len(info.get("description", "").strip()) < 20
            ):
                result.add_suggestion(
                    "Add a more detailed description (at least 20 characters)"
                )

        # Check paths
        paths = spec.get("paths", {})
        result.endpoint_count = len(paths)

        if not paths:
            result.add_error("No API paths defined")
        elif result.endpoint_count < 2:
            result.add_suggestion("Consider adding more endpoints for a complete API")

        # Check components/schemas
        components = spec.get("components", {})
        schemas = components.get("schemas", {})
        result.schema_count = len(schemas)

        if result.endpoint_count > 0 and result.schema_count == 0:
            result.add_suggestion("Define reusable schemas in components section")

        # Check for examples
        result.has_examples = self._check_for_examples(spec)
        if not result.has_examples:
            result.add_suggestion(
                "Add request/response examples for better developer experience"
            )

    def _validate_security_schemes(
        self, spec: Dict[str, Any], result: OpenAPIValidationResult
    ) -> None:
        """Validate security schemes in OpenAPI specification.

        Args:
            spec: OpenAPI specification dictionary
            result: Validation result to update
        """
        components = spec.get("components", {})
        security_schemes = components.get("securitySchemes", {})

        result.has_security = len(security_schemes) > 0 or "security" in spec

        if security_schemes:
            for scheme_name, scheme_data in security_schemes.items():
                if isinstance(scheme_data, dict):
                    scheme_type = scheme_data.get("type", "unknown")
                    result.auth_schemes.append(f"{scheme_type}:{scheme_name}")

        # Check if endpoints have security applied
        paths = spec.get("paths", {})
        secured_endpoints = 0
        total_endpoints = 0

        for path_data in paths.values():
            for method, method_data in path_data.items():
                if method.lower() in ["get", "post", "put", "delete", "patch"]:
                    total_endpoints += 1
                    if isinstance(method_data, dict) and "security" in method_data:
                        secured_endpoints += 1

        # Global security applies to all endpoints
        if "security" in spec:
            secured_endpoints = total_endpoints

        if result.endpoint_count > 0 and not result.has_security:
            result.add_suggestion(
                "Consider adding security schemes for production APIs"
            )
        elif result.has_security and secured_endpoints < total_endpoints:
            result.add_warning(
                f"Only {secured_endpoints}/{total_endpoints} endpoints have security applied"
            )

    def _validate_error_responses(
        self, spec: Dict[str, Any], result: OpenAPIValidationResult
    ) -> None:
        """Validate error response documentation.

        Args:
            spec: OpenAPI specification dictionary
            result: Validation result to update
        """
        paths = spec.get("paths", {})
        total_endpoints = 0
        endpoints_with_errors = 0
        all_status_codes = set()

        for path_data in paths.values():
            for method, method_data in path_data.items():
                if method.lower() in ["get", "post", "put", "delete", "patch"]:
                    total_endpoints += 1

                    if isinstance(method_data, dict):
                        responses = method_data.get("responses", {})
                        status_codes = [
                            int(code) for code in responses.keys() if code.isdigit()
                        ]
                        all_status_codes.update(status_codes)

                        # Check for error responses (4xx, 5xx)
                        has_4xx = any(400 <= code < 500 for code in status_codes)
                        has_5xx = any(500 <= code < 600 for code in status_codes)

                        if has_4xx or has_5xx:
                            endpoints_with_errors += 1

        result.documented_status_codes = sorted(list(all_status_codes))
        result.has_error_responses = endpoints_with_errors > 0

        if total_endpoints > 0:
            result.error_response_coverage = (
                endpoints_with_errors / total_endpoints
            ) * 100

        # Check for common error status codes
        common_errors = [400, 401, 403, 404, 422, 429, 500, 503]
        missing_common_errors = [
            code for code in common_errors if code not in all_status_codes
        ]

        if missing_common_errors and result.endpoint_count > 0:
            result.add_suggestion(
                f"Consider documenting common error responses: {missing_common_errors}"
            )

        if result.error_response_coverage < 50 and result.endpoint_count > 0:
            result.add_warning(
                f"Only {result.error_response_coverage:.1f}% of endpoints document error responses"
            )

    def _calculate_completeness_score(
        self, spec: Dict[str, Any], result: OpenAPIValidationResult
    ) -> None:
        """Calculate OpenAPI specification completeness score.

        Args:
            spec: OpenAPI specification dictionary
            result: Validation result to update
        """
        score_components = []

        # Basic structure (30 points)
        info = spec.get("info", {})
        if info.get("title") and info.get("version"):
            score_components.append(15)
        if info.get("description") and len(info.get("description", "").strip()) >= 20:
            score_components.append(15)

        # Endpoints (25 points)
        if result.endpoint_count > 0:
            score_components.append(15)
            if result.endpoint_count >= 3:
                score_components.append(10)

        # Schemas (15 points)
        if result.schema_count > 0:
            score_components.append(10)
            if result.schema_count >= 3:
                score_components.append(5)

        # Security (15 points)
        if result.has_security:
            score_components.append(15)

        # Examples (10 points)
        if result.has_examples:
            score_components.append(10)

        # Error responses (5 points)
        if result.has_error_responses:
            score_components.append(5)

        result.completeness_score = sum(score_components)

    def _check_for_examples(self, spec: Dict[str, Any]) -> bool:
        """Check if OpenAPI specification contains examples.

        Args:
            spec: OpenAPI specification dictionary

        Returns:
            True if examples are found, False otherwise
        """
        # Check for examples in paths
        paths = spec.get("paths", {})
        for path_data in paths.values():
            for method_data in path_data.values():
                if isinstance(method_data, dict):
                    # Check request body examples
                    if "requestBody" in method_data:
                        request_body = method_data["requestBody"]
                        if self._has_examples_in_content(
                            request_body.get("content", {})
                        ):
                            return True

                    # Check response examples
                    responses = method_data.get("responses", {})
                    for response_data in responses.values():
                        if isinstance(response_data, dict):
                            if self._has_examples_in_content(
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

    def _has_examples_in_content(self, content: Dict[str, Any]) -> bool:
        """Check if content section has examples.

        Args:
            content: Content section from OpenAPI spec

        Returns:
            True if examples are found, False otherwise
        """
        for media_type_data in content.values():
            if isinstance(media_type_data, dict):
                if "example" in media_type_data or "examples" in media_type_data:
                    return True
                schema = media_type_data.get("schema", {})
                if isinstance(schema, dict) and "example" in schema:
                    return True
        return False
