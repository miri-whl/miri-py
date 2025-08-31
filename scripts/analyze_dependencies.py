#!/usr/bin/env python3
"""
Analyze all project dependencies with MIRI linter.

This script runs the MIRI linter against all installed packages
to generate a comprehensive report of real-world package quality.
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


def run_miri_lint(package_path: Path) -> Dict[str, Any] | None:
    """Run MIRI linter on a package and return JSON results."""
    try:
        # Run miri lint with JSON output
        result = subprocess.run(
            [
                sys.executable,
                "-m",
                "miri_py.cli.main",
                "lint",
                str(package_path),
                "--format=json",
            ],
            capture_output=True,
            text=True,
            timeout=60,
        )

        if result.returncode == 0:
            # Parse JSON output
            return json.loads(result.stdout)
        else:
            print(f"❌ Linter failed for {package_path.name}: {result.stderr}")
            return None

    except subprocess.TimeoutExpired:
        print(f"⏱️  Timeout analyzing {package_path.name}")
        return None
    except json.JSONDecodeError as e:
        print(f"📄 JSON parse error for {package_path.name}: {e}")
        return None
    except Exception as e:
        print(f"💥 Error analyzing {package_path.name}: {e}")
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
        "rich_click",
        "pathspec",
        "pygments",
        "typing_extensions",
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

        # Run MIRI linter
        lint_result = run_miri_lint(package_path)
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
            f"{'Package':<20} {'Score':<8} {'Compliance':<12} {'Standard WHL':<12} {'MIRI':<8} {'Quality':<8} {'Practices':<8}"
        )
        print("-" * 90)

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
                f"{package:<20} {overall:<8.1f} {compliance:<12} {standard:<12.1f} {miri:<8.1f} {quality:<8.1f} {practices:<8.1f}"
            )
            total_score += overall

        avg_score = total_score / len(results)
        print("-" * 90)
        print(f"{'AVERAGE':<20} {avg_score:<8.1f}")

        # Save detailed results
        output_file = Path("dependency_analysis_report.json")
        with open(output_file, "w") as f:
            json.dump(results, f, indent=2, default=str)

        print(f"\n💾 Detailed results saved to: {output_file}")

        # Key insights
        print(f"\n🔍 KEY INSIGHTS:")
        print(f"   • Analyzed {len(results)} packages successfully")
        print(f"   • Average MIRI score: {avg_score:.1f}/100")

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


if __name__ == "__main__":
    main()
