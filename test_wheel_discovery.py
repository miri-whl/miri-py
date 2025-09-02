#!/usr/bin/env python3
"""Test script for the wheel discovery engine."""

import sys
from pathlib import Path

# Add src to path so we can import our modules
sys.path.insert(0, str(Path(__file__).parent / "src"))

from miri_py.linter.wheel_discovery import WheelDiscoveryEngine


def test_wheel_discovery():
    """Test wheel discovery with an installed package."""
    engine = WheelDiscoveryEngine()

    # Test with anyio package we know exists
    anyio_path = Path(".venv/lib/python3.13/site-packages/anyio")

    if not anyio_path.exists():
        print("❌ anyio package not found in .venv")
        return

    print(f"🔍 Testing wheel discovery for: {anyio_path}")

    # Test package info extraction
    package_info = engine._extract_package_info(anyio_path)
    if package_info:
        name, version = package_info
        print(f"✅ Extracted package info: {name} v{version}")
    else:
        print("❌ Failed to extract package info")
        return

    # Test wheel discovery (without download)
    result = engine.find_wheel_for_package(anyio_path, download_if_missing=False)

    print(f"\n📊 Discovery Result:")
    print(f"  Package: {result.package_name} v{result.package_version}")

    # Check for dist-info RED FLAG
    if result.dist_info_missing:
        print(f"  🚨 RED FLAG: .dist-info directory MISSING!")
        print(f"      This indicates improper installation or corruption")
    else:
        print(f"  ✅ .dist-info found: {result.dist_info_path}")

    if result.wheel_path:
        print(f"  ✅ Wheel found: {result.wheel_path}")
        print(f"  📍 Source: {result.source}")
    else:
        print(f"  ❌ Wheel not found: {result.error}")

    print(f"  🧹 Cleanup needed: {result.cleanup_needed}")

    # Test with a fake package to demonstrate RED FLAG detection
    print(f"\n🔍 Testing RED FLAG detection with fake package...")
    fake_path = Path(".venv/lib/python3.13/site-packages/nonexistent_package")
    fake_result = engine.find_wheel_for_package(fake_path, download_if_missing=False)

    if fake_result.dist_info_missing:
        print(f"  🚨 RED FLAG correctly detected for missing package!")
    else:
        print(f"  ❌ RED FLAG detection failed")


if __name__ == "__main__":
    test_wheel_discovery()
