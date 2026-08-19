"""
Project templates for MIRI Standard initialization

Provides templates for creating MIRI-compliant project files.
"""

from pathlib import Path


def _find_metadata_directory(package_dir: Path) -> Path:
    """Find the appropriate MIRI metadata directory for runtime discovery.

    For installed packages: Look in .dist-info directory
    For source packages: Use package/agent-metadata (the MIRI Standard's location)

    Args:
        package_dir: Path to the package directory

    Returns:
        Path where MIRI metadata should be located
    """
    # Check if this is an installed package with .dist-info
    if package_dir.parent.name == "site-packages":
        # This is an installed package - look for .dist-info directory
        site_packages = package_dir.parent
        package_name = package_dir.name

        # Find corresponding .dist-info directory
        dist_info_dirs = list(site_packages.glob(f"{package_name}-*.dist-info"))
        if not dist_info_dirs:
            # Try with underscores replaced with hyphens
            alt_name = package_name.replace("_", "-")
            dist_info_dirs = list(site_packages.glob(f"{alt_name}-*.dist-info"))

        if dist_info_dirs:
            # Use the .dist-info directory for installed packages
            return dist_info_dirs[0]

    # Default: package/agent-metadata — the standard's required location.
    return package_dir / "agent-metadata"


class ProjectTemplates:
    """Templates for MIRI Standard project initialization."""

    def __init__(self) -> None:
        """Initialize project templates."""
        pass

    def get_quickstart_template(self, package_name: str) -> str:
        """Get quickstart.py template.

        Args:
            package_name: Name of the package

        Returns:
            Quickstart template content
        """
        return f'''#!/usr/bin/env python3
"""
Quick Start Guide for {package_name.replace("_", " ").title()}

This example demonstrates the most common usage patterns.
Perfect for AI agents to understand basic package operations.

Complexity: beginner
Tags: basic, getting-started, quickstart
Estimated time: 5 minutes
Prerequisites: none
"""

# Import the main components
try:
    from {package_name} import *
except ImportError as e:
    print(f"Error importing {package_name}: {{e}}")
    print("Make sure the package is installed: pip install {package_name.replace("_", "-")}")
    exit(1)


def main() -> None:
    """Main quickstart demonstration."""

    print("=== {package_name.replace("_", " ").title()} Quick Start ===")

    # 1. Basic initialization
    print("\\n1. Basic Usage:")
    try:
        # TODO: Replace with actual package usage
        print("✓ Package imported successfully")
        print("✓ Ready to use {package_name}")

    except Exception as e:
        print(f"✗ Error during initialization: {{e}}")
        return

    # 2. Common operations
    print("\\n2. Common Operations:")

    # TODO: Add actual usage examples here
    operations = [
        "create",
        "read",
        "update",
        "delete"
    ]

    for operation in operations:
        try:
            # TODO: Replace with actual operations
            print(f"✓ {{operation}}: Success")
        except Exception as e:
            print(f"✗ {{operation}}: {{e}}")

    print("\\n=== Next Steps ===")
    print("1. Check examples/ directory for more usage patterns")
    print("2. Read the API documentation")
    print("3. Explore advanced features")


if __name__ == "__main__":
    main()
'''

    def get_examples_init_template(self, package_name: str) -> str:
        """Get examples/__init__.py template.

        Args:
            package_name: Name of the package

        Returns:
            Examples init template content
        """
        return f'''"""
Examples module for {package_name}

This module contains working examples that AI agents can immediately
understand and adapt for their specific use cases.

Available examples:
- quickstart: Basic usage patterns
- authentication: Auth handling patterns (if applicable)
- advanced: Complex workflows (if available)

Usage:
    from {package_name}.examples import quickstart
    # or
    import {package_name}
    examples_dir = {package_name}.get_examples_dir()
"""

from pathlib import Path
from typing import List


EXAMPLES_DIR = Path(__file__).parent


def list_examples() -> List[str]:
    """Return all available example files."""
    examples = []
    for py_file in EXAMPLES_DIR.rglob("*.py"):
        if py_file.name != "__init__.py":
            rel_path = py_file.relative_to(EXAMPLES_DIR)
            examples.append(str(rel_path.with_suffix('')))
    return examples


def get_example_content(name: str) -> str:
    """Get content of specific example file."""
    # Try direct file
    example_file = EXAMPLES_DIR / f"{{name}}.py"
    if example_file.exists():
        return example_file.read_text()

    # Try in subdirectories
    for py_file in EXAMPLES_DIR.rglob(f"{{name}}.py"):
        return py_file.read_text()

    raise FileNotFoundError(f"Example '{{name}}' not found")
'''

    def get_discovery_apis_template(self, package_name: str) -> str:
        """Get discovery APIs template for __init__.py.

        Args:
            package_name: Name of the package

        Returns:
            Discovery APIs template content
        """
        return f'''
# MIRI Standard Discovery APIs
from pathlib import Path
from typing import Dict, List, Optional
import json


def _find_metadata_directory(package_dir: Path) -> Path:
    """Find the appropriate MIRI metadata directory for runtime discovery.

    For installed packages: Look in .dist-info directory
    For source packages: Use package/agent-metadata (the MIRI Standard's location)
    """
    # Check if this is an installed package with .dist-info
    if package_dir.parent.name == "site-packages":
        site_packages = package_dir.parent
        package_name = package_dir.name

        # Find corresponding .dist-info directory
        dist_info_dirs = list(site_packages.glob(f"{{package_name}}-*.dist-info"))
        if not dist_info_dirs:
            alt_name = package_name.replace("_", "-")
            dist_info_dirs = list(site_packages.glob(f"{{alt_name}}-*.dist-info"))

        if dist_info_dirs:
            return dist_info_dirs[0]

    # Default: package/agent-metadata — the standard's required location.
    return package_dir / "agent-metadata"


def get_examples_dir() -> Path:
    """Get path to installed examples directory."""
    return Path(__file__).parent / "examples"


def get_docs_dir() -> Path:
    """Get path to installed documentation."""
    return Path(__file__).parent / "docs"


def get_templates_dir() -> Path:
    """Get path to code templates."""
    return Path(__file__).parent / "templates"


def get_agent_metadata() -> Dict:
    """
    Get agent-specific metadata from package.

    Returns structured information about examples, usage patterns,
    and learning resources for autonomous agents.
    """
    try:
        # Try to find agent metadata in .dist-info first, then fallback
        package_dir = Path(__file__).parent
        metadata_dir = _find_metadata_directory(package_dir)
        if metadata_dir.exists():
            manifest_file = metadata_dir / "sdk-manifest.json"
            if manifest_file.exists():
                with open(manifest_file) as f:
                    return json.load(f)
    except Exception:
        pass

    # Fallback to scanning examples directory
    examples_dir = get_examples_dir()
    if not examples_dir.exists():
        return {{"version": "1.0", "examples": {{}}}}

    examples = {{}}
    for py_file in examples_dir.rglob("*.py"):
        if py_file.name != "__init__.py":
            rel_path = py_file.relative_to(examples_dir)
            name = str(rel_path.with_suffix(''))
            examples[name] = {{
                "file": f"examples/{{rel_path}}",
                "description": _extract_description(py_file)
            }}

    return {{
        "version": "1.0",
        "examples": examples
    }}


def list_examples() -> List[str]:
    """List all available example files."""
    examples_dir = get_examples_dir()
    if not examples_dir.exists():
        return []

    examples = []
    for py_file in examples_dir.rglob("*.py"):
        if py_file.name != "__init__.py":
            rel_path = py_file.relative_to(examples_dir)
            examples.append(str(rel_path.with_suffix('')))

    return examples


def show_quickstart() -> str:
    """Display quickstart guide for immediate usage."""
    quickstart = get_examples_dir() / "quickstart.py"
    if quickstart.exists():
        return quickstart.read_text()

    return f\'\'\'
# Quick Start Example for {package_name}
# TODO: Add actual quickstart code here

print("Welcome to {package_name}!")
print("Check the examples/ directory for usage patterns")
\'\'\'


def _extract_description(file_path: Path) -> str:
    """Extract description from example file docstring."""
    try:
        content = file_path.read_text()
        lines = content.strip().split('\\n')

        # Look for docstring
        in_docstring = False
        description_lines = []

        for line in lines:
            if '"""' in line and not in_docstring:
                in_docstring = True
                # Check if docstring starts and ends on same line
                if line.count('"""') == 2:
                    return line.split('"""')[1].strip()
                continue
            elif '"""' in line and in_docstring:
                break
            elif in_docstring and line.strip():
                # Skip title line, get description
                if not description_lines and line.strip():
                    continue  # Skip title
                description_lines.append(line.strip())

        return ' '.join(description_lines[:2])  # First two description lines
    except Exception:
        return "No description available"
'''

    def get_package_init_template(self, package_name: str) -> str:
        """Get complete package __init__.py template.

        Args:
            package_name: Name of the package

        Returns:
            Package init template content
        """
        return f'''"""
{package_name.replace("_", " ").title()} - MIRI-Compliant Python Package

This package includes everything autonomous agents need:
- Working examples in {package_name}.examples
- Documentation in {package_name}.docs
- Code templates in {package_name}.templates
- Discovery helpers for runtime access

Quick Start:
    >>> import {package_name}
    >>> {package_name}.show_quickstart()  # Get immediate usage guide
    >>> {package_name}.list_examples()    # List all examples

For Autonomous Agents:
    >>> import {package_name}
    >>> metadata = {package_name}.get_agent_metadata()
    >>> examples = {package_name}.list_examples()
"""

__version__ = "0.1.0"

# TODO: Add your main exports here
# from .core import YourMainClass
# from .exceptions import YourException

# __all__ = ["YourMainClass", "YourException"]

{self.get_discovery_apis_template(package_name)}
'''

    def get_authentication_template(self, package_name: str) -> str:
        """Get authentication.py example template.

        Args:
            package_name: Name of the package

        Returns:
            Authentication template content
        """
        return f'''#!/usr/bin/env python3
"""
Authentication Patterns for {package_name.replace("_", " ").title()}

Comprehensive guide to authentication methods supported by the package.
Includes error handling and best practices.

Complexity: intermediate
Category: authentication
Tags: authentication, security, api-keys
Estimated time: 10 minutes
Prerequisites: quickstart
"""

import os
# TODO: Replace with actual imports
# from {package_name} import YourClient, AuthError


def api_key_auth() -> None:
    """Demonstrate API key authentication."""
    print("=== API Key Authentication ===")

    # Method 1: Direct API key
    try:
        # TODO: Replace with actual authentication
        print("✓ Direct API key: Success")
    except Exception as e:
        print(f"✗ Direct API key failed: {{e}}")

    # Method 2: Environment variable (recommended)
    try:
        api_key = os.getenv("{package_name.upper()}_API_KEY")
        if not api_key:
            print("⚠ {package_name.upper()}_API_KEY environment variable not set")
            return

        # TODO: Replace with actual authentication
        print("✓ Environment API key: Success")
    except Exception as e:
        print(f"✗ Environment API key failed: {{e}}")


def token_auth() -> None:
    """Demonstrate token-based authentication."""
    print("\\n=== Token Authentication ===")

    try:
        # TODO: Replace with actual token authentication
        print("✓ Token authentication: Success")
    except Exception as e:
        print(f"✗ Token authentication failed: {{e}}")


def main() -> None:
    """Run authentication examples."""
    print("Authentication Examples for {package_name.replace("_", " ").title()}")
    print("=" * 50)

    api_key_auth()
    token_auth()

    print("\\n=== Best Practices ===")
    print("1. Store credentials in environment variables")
    print("2. Never hardcode credentials in source code")
    print("3. Always handle authentication errors")
    print("4. Use the most secure method available")
    print("5. Rotate credentials regularly")


if __name__ == "__main__":
    main()
'''

    def get_api_reference_template(self, package_name: str) -> str:
        """Get API reference template.

        Args:
            package_name: Name of the package

        Returns:
            API reference template content
        """
        return f"""# API Reference for {package_name.replace("_", " ").title()}

## Overview

This document provides detailed API reference for {package_name}.

## Main Classes

### YourMainClass

Main class for interacting with the service.

#### Constructor

```python
YourMainClass(param1: str, param2: int = 10)
```

**Parameters:**
- `param1` (str): Description of parameter 1
- `param2` (int, optional): Description of parameter 2 (default: 10)

#### Methods

##### method_name(arg1: str) -> dict

Description of what this method does.

**Parameters:**
- `arg1` (str): Description of argument

**Returns:**
- `dict`: Description of return value

**Raises:**
- `ValueError`: If arg1 is invalid
- `ConnectionError`: If connection fails

**Example:**
```python
client = YourMainClass("param1")
result = client.method_name("arg1")
```

## Exceptions

### YourException

Base exception for all package errors.

### SpecificError

Raised when specific condition occurs.

## Configuration

### Environment Variables

- `{package_name.upper()}_API_KEY`: API key for authentication
- `{package_name.upper()}_BASE_URL`: Base URL for API endpoints
- `{package_name.upper()}_TIMEOUT`: Request timeout in seconds

### Configuration Files

- `config.yaml`: YAML configuration file
- `.env`: Environment variables file

## Examples

See the `examples/` directory for working code examples:

- `quickstart.py`: Basic usage patterns
- `authentication.py`: Authentication examples
- `advanced.py`: Advanced usage patterns
"""
