#!/usr/bin/env python3
"""Test script for enhanced linter with package detection and batch validation.

This script tests the new package detection capabilities and batch validation
against real-world packages in the project's virtual environment.
"""

import sys
from pathlib import Path

# Add src to path so we can import miri_py
project_root = Path(__file__).parent.parent
sys.path.insert(0, str(project_root / "src"))

from miri_py.core.models import AppConfig
from miri_py.linter.main import MIRILinter


def test_package_detection():
    """Test enhanced package detection capabilities."""
    print("🔍 Testing Enhanced Package Detection")
    print("=" * 50)

    linter = MIRILinter(AppConfig(debug=True))

    # Test different package types
    test_cases = [
        # Current project (source directory)
        project_root,
        # Virtual environment packages (if available)
        project_root / ".venv" / "lib" / "python3.13" / "site-packages" / "click",
        project_root / ".venv" / "lib" / "python3.13" / "site-packages" / "rich",
    ]

    for test_path in test_cases:
        if test_path.exists():
            print(f"\n📦 Testing: {test_path}")
            try:
                package_info = linter._detect_package_info(test_path)
                print(f"  Name: {package_info.name}")
                print(f"  Version: {package_info.version}")
                print(f"  Type: {package_info.package_type}")
                print(f"  Size: {package_info.size_bytes:,} bytes")

                # Test if it's detected as installed package
                is_installed = linter._is_installed_package(test_path)
                is_dev_source = linter._is_development_source(test_path)
                print(f"  Is Installed: {is_installed}")
                print(f"  Is Dev Source: {is_dev_source}")

            except Exception as e:
                print(f"  ❌ Error: {e}")
        else:
            print(f"\n⚠️  Skipping (not found): {test_path}")


def test_single_package_validation():
    """Test validation of a single installed package."""
    print("\n\n🧪 Testing Single Package Validation")
    print("=" * 50)

    linter = MIRILinter(AppConfig(debug=True))

    # Test with a common installed package
    site_packages = project_root / ".venv" / "lib" / "python3.13" / "site-packages"
    test_packages = ["click", "rich", "pydantic"]

    for package_name in test_packages:
        package_path = site_packages / package_name
        if package_path.exists():
            print(f"\n📋 Validating: {package_name}")
            try:
                report = linter.validate(package_path)
                print(f"  Overall Score: {report.overall_score:.1f}/100")
                print(f"  Compliance Level: {report.compliance_level}")
                print(
                    f"  Standard WHL Score: {report.standard_whl_result.score:.1f}/100"
                )

                # Show any warnings or errors
                if report.standard_whl_result.warnings:
                    print(f"  Warnings: {len(report.standard_whl_result.warnings)}")
                if report.standard_whl_result.errors:
                    print(f"  Errors: {len(report.standard_whl_result.errors)}")

            except Exception as e:
                print(f"  ❌ Validation Error: {e}")
            break  # Just test one for now
        else:
            print(f"⚠️  Package not found: {package_name}")


def test_batch_validation():
    """Test batch validation of multiple packages."""
    print("\n\n📦 Testing Batch Validation")
    print("=" * 50)

    linter = MIRILinter(AppConfig(debug=True))

    # Test batch validation on a subset of site-packages
    site_packages = project_root / ".venv" / "lib" / "python3.13" / "site-packages"

    if site_packages.exists():
        print(f"🔍 Discovering packages in: {site_packages}")

        try:
            # Discover packages (limit to a few for testing)
            packages = linter._discover_packages(site_packages, "*")
            print(f"Found {len(packages)} packages")

            # Limit to first 3 packages for testing
            test_packages = packages[:3]
            print(f"Testing first {len(test_packages)} packages:")

            for pkg in test_packages:
                print(f"  - {pkg.name}")

            # Run batch validation
            print(f"\n🚀 Running batch validation...")
            reports = []

            for package_path in test_packages:
                try:
                    print(f"  Validating {package_path.name}...")
                    report = linter.validate(package_path)
                    reports.append(report)
                    print(f"    Score: {report.overall_score:.1f}/100")
                except Exception as e:
                    print(f"    ❌ Error: {e}")

            # Summary
            if reports:
                avg_score = sum(r.overall_score for r in reports) / len(reports)
                print(f"\n📊 Batch Validation Summary:")
                print(f"  Packages Validated: {len(reports)}")
                print(f"  Average Score: {avg_score:.1f}/100")
                print(
                    f"  Score Range: {min(r.overall_score for r in reports):.1f} - {max(r.overall_score for r in reports):.1f}"
                )

        except Exception as e:
            print(f"❌ Batch validation error: {e}")
    else:
        print(f"⚠️  Site-packages not found: {site_packages}")


def main():
    """Run all tests."""
    print("🧪 MIRI Linter Enhanced Features Test")
    print("=" * 60)

    try:
        test_package_detection()
        test_single_package_validation()
        test_batch_validation()

        print("\n\n✅ All tests completed!")

    except KeyboardInterrupt:
        print("\n\n⚠️  Tests interrupted by user")
    except Exception as e:
        print(f"\n\n❌ Test suite error: {e}")
        import traceback

        traceback.print_exc()


if __name__ == "__main__":
    main()
