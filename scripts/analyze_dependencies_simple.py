#!/usr/bin/env python3
"""
Analyze project dependencies with MIRI linter (source code analysis).

This script runs the MIRI linter against installed package source code
to generate a report of real-world package quality.
"""

import importlib.util
import json
import site
import subprocess
import sys
from pathlib import Path
from typing import Any, Dict, List


def get_package_location(package_name: str) -> Path | None:
    """Find the installation location of a package."""
    try:
        # Try to import the package and get its location
        spec = importlib.util.find_spec(package_name)
        if spec and spec.origin:
            # Get the package directory (parent of __init__.py)
            package_path = Path(spec.origin).parent
            return package_path
    except (ImportError, AttributeError, ModuleNotFoundError):
        pass

    # Fallback: search in site-packages
    for site_dir in site.getsitepackages():
        site_path = Path(site_dir)
        potential_paths = [
            site_path / package_name,
            site_path / package_name.replace("-", "_"),
            site_path / package_name.replace("_", "-"),
        ]

        for path in potential_paths:
            if path.exists() and path.is_dir():
                return path

    return None


def analyze_package_directly(package_path: Path) -> Dict[str, Any]:
    """Analyze package directly using our linter components."""
    try:
        # Import our linter
        from miri_py.linter import MIRILinter

        # Create linter instance
        linter = MIRILinter()

        # Run validation
        result = linter.validate(package_path)

        # Convert to dict for JSON serialization
        return result.dict()

    except Exception as e:
        print(f"💥 Direct analysis error for {package_path.name}: {e}")
        return None


def main():
    """Main analysis function."""
    # List of main dependencies to analyze
    packages = [
        "attrs",
        "click",
        "jinja2",
        "jsonschema",
        "pydantic",
        "rich",
        "pathspec",
        "pygments",
    ]

    print("🔍 MIRI Dependency Analysis Report")
    print("=" * 50)
    print(f"Analyzing {len(packages)} packages with MIRI linter...\n")

    results = []

    for package_name in packages:
        print(f"📦 Analyzing {package_name}...")

        # Find package location
        package_path = get_package_location(package_name)
        if not package_path:
            print(f"❓ Could not locate {package_name}")
            continue

        print(f"   📁 Found at: {package_path}")

        # Check if it's a valid Python package directory
        if not (package_path / "__init__.py").exists():
            print(f"   ❌ Not a valid Python package (no __init__.py)")
            continue

        # Run MIRI linter directly
        lint_result = analyze_package_directly(package_path)
        if lint_result:
            results.append(
                {
                    "package": package_name,
                    "path": str(package_path),
                    "result": lint_result,
                }
            )

            # Extract key metrics
            overall_score = lint_result.get("overall_score", 0)
            compliance_level = lint_result.get("compliance_level", "unknown")

            print(f"   ✅ Score: {overall_score:.1f}/100 ({compliance_level})")
        else:
            print(f"   ❌ Analysis failed")

        print()

    # Generate summary report
    if results:
        print("\n📊 SUMMARY REPORT")
        print("=" * 50)

        # Sort by overall score
        results.sort(key=lambda x: x["result"].get("overall_score", 0), reverse=True)

        print(
            f"{'Package':<15} {'Score':<8} {'Compliance':<12} {'Standard':<10} {'MIRI':<8} {'Quality':<8} {'Practices':<10}"
        )
        print("-" * 85)

        total_score = 0
        for result in results:
            package = result["package"]
            data = result["result"]

            overall = data.get("overall_score", 0)
            compliance = data.get("compliance_level", "unknown")

            # Extract layer scores
            standard = data.get("standard_whl_result", {}).get("score", 0)
            miri = data.get("miri_compliance_result", {}).get("score", 0)
            quality = data.get("quality_assessment_result", {}).get("score", 0)
            practices = data.get("best_practices_result", {}).get("score", 0)

            print(
                f"{package:<15} {overall:<8.1f} {compliance:<12} {standard:<10.1f} {miri:<8.1f} {quality:<8.1f} {practices:<10.1f}"
            )
            total_score += overall

        avg_score = total_score / len(results)
        print("-" * 85)
        print(f"{'AVERAGE':<15} {avg_score:<8.1f}")

        # Save detailed results
        output_file = Path("dependency_analysis_report.json")
        with open(output_file, "w") as f:
            json.dump(results, f, indent=2, default=str)

        print(f"\n💾 Detailed results saved to: {output_file}")

        # Key insights
        print(f"\n🔍 KEY INSIGHTS:")
        print(f"   • Analyzed {len(results)} packages successfully")
        print(f"   • Average MIRI score: {avg_score:.1f}/100")

        if results:
            best = max(results, key=lambda x: x["result"].get("overall_score", 0))
            worst = min(results, key=lambda x: x["result"].get("overall_score", 0))

            print(
                f"   • Best performing: {best['package']} ({best['result']['overall_score']:.1f}/100)"
            )
            print(
                f"   • Needs improvement: {worst['package']} ({worst['result']['overall_score']:.1f}/100)"
            )

            # MIRI compliance analysis
            miri_scores = [
                r["result"].get("miri_compliance_result", {}).get("score", 0)
                for r in results
            ]
            avg_miri = sum(miri_scores) / len(miri_scores)
            print(
                f"   • Average MIRI compliance: {avg_miri:.1f}/100 (shows room for improvement!)"
            )

            # Standard WHL analysis
            standard_scores = [
                r["result"].get("standard_whl_result", {}).get("score", 0)
                for r in results
            ]
            avg_standard = sum(standard_scores) / len(standard_scores)
            print(f"   • Average Standard WHL: {avg_standard:.1f}/100")

            # Quality analysis
            quality_scores = [
                r["result"].get("quality_assessment_result", {}).get("score", 0)
                for r in results
            ]
            avg_quality = sum(quality_scores) / len(quality_scores)
            print(f"   • Average Quality: {avg_quality:.1f}/100")

            # Best practices analysis
            practices_scores = [
                r["result"].get("best_practices_result", {}).get("score", 0)
                for r in results
            ]
            avg_practices = sum(practices_scores) / len(practices_scores)
            print(f"   • Average Best Practices: {avg_practices:.1f}/100")


if __name__ == "__main__":
    main()
