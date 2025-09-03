#!/usr/bin/env python3
"""Simple test for wheel discovery concepts."""

import subprocess
from pathlib import Path


def test_basic_concepts():
    """Test basic wheel discovery concepts."""

    print("🔍 Basic Wheel Discovery Concepts Test")
    print("=" * 50)

    # 1. Check pip cache directory
    print("\n1. Pip Cache Discovery:")
    try:
        result = subprocess.run(
            ["pip", "cache", "dir"], capture_output=True, text=True, check=True
        )
        cache_dir = Path(result.stdout.strip())
        print(f"   Cache directory: {cache_dir}")

        wheels_dir = cache_dir / "wheels"
        if wheels_dir.exists():
            wheel_count = len(list(wheels_dir.rglob("*.whl")))
            print(f"   Wheels found: {wheel_count}")

            # Show a few examples
            for i, wheel in enumerate(wheels_dir.rglob("*.whl")):
                if i >= 3:  # Just show first 3
                    break
                print(f"   Example: {wheel.name}")
        else:
            print("   No wheels directory found")

    except Exception as e:
        print(f"   Error: {e}")

    # 2. Check site-packages structure
    print("\n2. Site-packages Discovery:")
    site_packages = Path(".venv/lib/python3.13/site-packages")
    if site_packages.exists():
        print(f"   Site-packages: {site_packages}")

        # Count packages and dist-info
        packages = [
            p
            for p in site_packages.iterdir()
            if p.is_dir() and not p.name.endswith(".dist-info")
        ]
        dist_infos = [
            p for p in site_packages.iterdir() if p.name.endswith(".dist-info")
        ]

        print(f"   Package directories: {len(packages)}")
        print(f"   Dist-info directories: {len(dist_infos)}")

        # Show examples of package matching
        print("\n   Package → Dist-info matching examples:")
        for package_dir in packages[:5]:  # First 5 packages
            package_name = package_dir.name
            normalized_name = package_name.lower().replace("_", "-")

            # Look for matching dist-info
            matching_dist_info = None
            for dist_info in dist_infos:
                dist_name = dist_info.name
                if "-" in dist_name:
                    name_part = dist_name.rsplit("-", 1)[0].lower().replace("_", "-")
                    if name_part == normalized_name:
                        matching_dist_info = dist_info
                        break

            status = "✅" if matching_dist_info else "❌"
            print(
                f"   {status} {package_name} → {matching_dist_info.name if matching_dist_info else 'NOT FOUND'}"
            )

    # 3. Test wheel naming patterns
    print("\n3. Wheel Naming Analysis:")
    cache_dir = Path.home() / "Library/Caches/pip"
    wheels_dir = cache_dir / "wheels"

    if wheels_dir.exists():
        all_wheels = list(wheels_dir.rglob("*.whl"))
        print(f"   Total wheels in cache: {len(all_wheels)}")

        # Analyze naming patterns
        for wheel in all_wheels[:5]:
            name = wheel.name
            parts = name.split("-")
            if len(parts) >= 3:
                package_name = parts[0]
                version = parts[1]
                print(f"   {package_name} v{version} → {name}")


if __name__ == "__main__":
    test_basic_concepts()
