#!/usr/bin/env python3
"""Test script for wheel discovery engine."""

from pathlib import Path

from src.miri_py.linter.discovery import DiscoveryStrategy, WheelDiscoveryEngine


def test_wheel_discovery():
    """Test wheel discovery against known packages."""

    engine = WheelDiscoveryEngine()

    # Test with a known package in our virtual environment
    site_packages = Path(".venv/lib/python3.13/site-packages")

    # Find some packages to test
    test_packages = ["click", "pydantic", "mkdocs", "rich"]

    print("🔍 Testing Wheel Discovery Engine")
    print("=" * 50)

    for package_name in test_packages:
        package_path = site_packages / package_name

        if package_path.exists():
            print(f"\n📦 Testing: {package_name}")
            print(f"   Path: {package_path}")

            # Try discovery
            result = engine.find_wheel_for_package(
                package_path,
                strategies=[DiscoveryStrategy.PIP_CACHE, DiscoveryStrategy.DIST_INFO],
            )

            print(f"   Status: {result.status}")
            if result.wheel_path:
                print(f"   Wheel: {result.wheel_path}")
            if result.error_message:
                print(f"   Error: {result.error_message}")
            if result.metadata:
                package_info = result.metadata.get("package_info", {})
                print(f"   Version: {package_info.get('version', 'unknown')}")
                print(
                    f"   Dist-info: {package_info.get('dist_info_path', 'not found')}"
                )

                attempts = result.metadata.get("all_attempts", [])
                for attempt in attempts:
                    print(f"   - {attempt['strategy']}: {attempt['status']}")
        else:
            print(f"\n📦 Package {package_name} not found in virtual environment")

    print("\n" + "=" * 50)
    print("🏁 Discovery test complete!")


if __name__ == "__main__":
    test_wheel_discovery()
