#!/usr/bin/env python3
"""Test wheel discovery with our own packages that we know have wheels."""

import sys

sys.path.insert(0, "src")

from pathlib import Path

from miri_py.linter.discovery import WheelDiscoveryEngine


def test_our_wheels():
    """Test wheel discovery with packages we built."""

    engine = WheelDiscoveryEngine()

    print("🔍 Testing Our Generated Wheels")
    print("=" * 50)

    # Test download strategy with our Weather API package
    print("\n📦 Testing Download Strategy:")
    print("   Package: weather-api v1.0.0")

    result = engine.download_wheel_for_package("weather-api", "1.0.0")
    print(f"   Status: {result.status}")
    if result.wheel_path:
        print(f"   Downloaded to: {result.wheel_path}")
    if result.error_message:
        print(f"   Error: {result.error_message}")

    # Test pip cache lookup for packages with underscores vs hyphens
    print("\n📦 Testing Pip Cache Strategy:")
    print("   Looking for weather_api and task_management_saas in cache...")

    cache_dir = Path.home() / "Library/Caches/pip/wheels"
    if cache_dir.exists():
        for wheel in cache_dir.rglob("*.whl"):
            name = wheel.name
            if "weather_api" in name or "task_management_saas" in name:
                print(f"   Found: {name}")
                print(f"   Path: {wheel}")

                # Try to create a fake package to test matching
                fake_package_path = Path("/tmp/weather_api")  # Simulate package path

                # Test if our engine would find this wheel
                from miri_py.linter.discovery.models import PackageIdentifier
                from miri_py.linter.discovery.strategies import PipCacheStrategy

                # Create package identifier
                package = PackageIdentifier(
                    name="weather_api",
                    version="1.0.0",
                    installed_path=fake_package_path,
                )

                # Test cache strategy
                cache_strategy = PipCacheStrategy()
                cache_result = cache_strategy.discover_wheel(package)
                print(f"   Cache discovery: {cache_result.status}")
                if cache_result.wheel_path:
                    print(f"   Found wheel: {cache_result.wheel_path}")

    print("\n" + "=" * 50)
    print("🏁 Wheel test complete!")


if __name__ == "__main__":
    test_our_wheels()
