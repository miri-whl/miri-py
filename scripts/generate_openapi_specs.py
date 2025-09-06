#!/usr/bin/env python3
"""Standalone script to generate OpenAPI specifications for Weather API and SAAS App.

This script generates OpenAPI specs directly from the FastAPI applications
without requiring the full miri-py package dependencies.
"""

import json
import sys
from pathlib import Path
from typing import Any, Dict


def generate_openapi_for_weather_api():
    """Generate OpenAPI spec for Weather API."""
    print("🌤️  Generating OpenAPI for Weather API...")
    
    # Add the weather API source to Python path
    weather_api_src = Path("validation-frameworks/real-world-validation/services/weather-api/src")
    if weather_api_src.exists():
        sys.path.insert(0, str(weather_api_src))
    
    try:
        # Import the FastAPI app
        from weather_api.api import app
        
        # Generate OpenAPI spec
        spec = app.openapi()
        
        # Create output directory
        output_dir = weather_api_src.parent / "docs" / "api"
        output_dir.mkdir(parents=True, exist_ok=True)
        
        # Save JSON spec
        json_path = output_dir / "openapi.json"
        with json_path.open('w') as f:
            json.dump(spec, f, indent=2, ensure_ascii=False)
        
        # Update MIRI metadata
        update_miri_metadata_with_openapi(weather_api_src.parent, spec, "Weather API")
        
        print(f"   ✅ Generated: {json_path}")
        print(f"   📊 Endpoints: {len(spec.get('paths', {}))}")
        print(f"   🔧 Components: {len(spec.get('components', {}).get('schemas', {}))}")
        
        return True
        
    except Exception as e:
        print(f"   ❌ Error: {e}")
        return False


def generate_openapi_for_saas_app():
    """Generate OpenAPI spec for SAAS App."""
    print("🏢 Generating OpenAPI for SAAS App...")
    
    # Add the SAAS app source to Python path
    saas_app_src = Path("validation-frameworks/real-world-validation/services/saas-app/src")
    if saas_app_src.exists():
        sys.path.insert(0, str(saas_app_src))
    
    try:
        # Import the FastAPI app
        from saas_app.api import app
        
        # Generate OpenAPI spec
        spec = app.openapi()
        
        # Create output directory
        output_dir = saas_app_src.parent / "docs" / "api"
        output_dir.mkdir(parents=True, exist_ok=True)
        
        # Save JSON spec
        json_path = output_dir / "openapi.json"
        with json_path.open('w') as f:
            json.dump(spec, f, indent=2, ensure_ascii=False)
        
        # Update MIRI metadata
        update_miri_metadata_with_openapi(saas_app_src.parent, spec, "SAAS App")
        
        print(f"   ✅ Generated: {json_path}")
        print(f"   📊 Endpoints: {len(spec.get('paths', {}))}")
        print(f"   🔧 Components: {len(spec.get('components', {}).get('schemas', {}))}")
        
        return True
        
    except Exception as e:
        print(f"   ❌ Error: {e}")
        return False


def update_miri_metadata_with_openapi(service_path: Path, spec: Dict[str, Any], service_name: str):
    """Update MIRI metadata with OpenAPI information."""
    miri_dir = service_path / "miri-metadata"
    if not miri_dir.exists():
        return
    
    manifest_file = miri_dir / "sdk-manifest.json"
    if not manifest_file.exists():
        return
    
    try:
        # Load existing manifest
        with manifest_file.open() as f:
            manifest = json.load(f)
        
        # Add OpenAPI specification info
        api_spec_info = {
            "openapi_version": spec.get('openapi', '3.0.0'),
            "spec_file": "docs/api/openapi.json",
            "endpoints_count": len(spec.get('paths', {})),
            "schema_count": len(spec.get('components', {}).get('schemas', {})),
            "has_security": 'security' in spec or 'securitySchemes' in spec.get('components', {}),
            "has_examples": check_for_examples(spec),
            "service_type": service_name.lower().replace(' ', '_')
        }
        
        # Extract authentication schemes
        components = spec.get('components', {})
        security_schemes = components.get('securitySchemes', {})
        if security_schemes:
            auth_schemes = []
            for scheme_name, scheme_data in security_schemes.items():
                if isinstance(scheme_data, dict):
                    scheme_type = scheme_data.get('type', 'unknown')
                    auth_schemes.append(f"{scheme_type}:{scheme_name}")
            api_spec_info["auth_schemes"] = auth_schemes
        
        # Update manifest
        if "api_specification" not in manifest:
            manifest["api_specification"] = {}
        
        manifest["api_specification"].update(api_spec_info)
        manifest["miri_version"] = "0.2.0"
        
        # Save updated manifest
        with manifest_file.open('w') as f:
            json.dump(manifest, f, indent=2)
        
        print(f"   📋 Updated MIRI metadata: {manifest_file}")
        
    except Exception as e:
        print(f"   ⚠️  Could not update MIRI metadata: {e}")


def check_for_examples(spec: Dict[str, Any]) -> bool:
    """Check if the OpenAPI spec contains examples."""
    # Check for examples in paths
    paths = spec.get('paths', {})
    for path_data in paths.values():
        for method_data in path_data.values():
            if isinstance(method_data, dict):
                # Check request body examples
                if 'requestBody' in method_data:
                    request_body = method_data['requestBody']
                    if has_examples_in_content(request_body.get('content', {})):
                        return True
                
                # Check response examples
                responses = method_data.get('responses', {})
                for response_data in responses.values():
                    if isinstance(response_data, dict):
                        if has_examples_in_content(response_data.get('content', {})):
                            return True
    
    # Check for examples in components
    components = spec.get('components', {})
    schemas = components.get('schemas', {})
    for schema in schemas.values():
        if isinstance(schema, dict) and 'example' in schema:
            return True
    
    return False


def has_examples_in_content(content: Dict[str, Any]) -> bool:
    """Check if content section has examples."""
    for media_type_data in content.values():
        if isinstance(media_type_data, dict):
            if 'example' in media_type_data or 'examples' in media_type_data:
                return True
            schema = media_type_data.get('schema', {})
            if isinstance(schema, dict) and 'example' in schema:
                return True
    return False


def main():
    """Main function to generate OpenAPI specs for both services."""
    print("🚀 Generating OpenAPI Specifications for MIRI v0.2.0")
    print("=" * 60)
    
    success_count = 0
    
    # Generate Weather API spec
    if generate_openapi_for_weather_api():
        success_count += 1
    
    print()
    
    # Generate SAAS App spec
    if generate_openapi_for_saas_app():
        success_count += 1
    
    print()
    print("=" * 60)
    print(f"📊 Summary: {success_count}/2 services processed successfully")
    
    if success_count == 2:
        print("🎉 All OpenAPI specifications generated successfully!")
    else:
        print("⚠️  Some specifications failed to generate")
    
    return success_count == 2


if __name__ == "__main__":
    success = main()
    sys.exit(0 if success else 1)
