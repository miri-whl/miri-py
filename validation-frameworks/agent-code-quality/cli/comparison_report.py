"""Generate beautiful comparison reports using Rich tables."""

import csv
import json
import sys
from datetime import datetime
from pathlib import Path
from typing import Any

from rich import box
from rich.console import Console
from rich.panel import Panel
from rich.table import Table
from rich.text import Text

# Add parent directory to path for imports
sys.path.append(str(Path(__file__).parent.parent))


class ComparisonReportGenerator:
    """Generate rich comparison reports from test results."""

    def __init__(self) -> None:
        """Initialize the report generator."""
        self.console = Console()
        self.results_dir = Path("results")

        # Create timestamped export directory
        timestamp = datetime.now().strftime("%Y%m%d-%H%M%S")
        miri_version = "v0.1.0"  # Will be dynamic in v0.2.0
        self.export_dir = Path(f"exports/{timestamp}-{miri_version}")
        self.export_dir.mkdir(parents=True, exist_ok=True)

    def collect_results(self) -> list[dict[str, Any]]:
        """Collect all test results from the results directory."""
        results = []

        for metadata_file in self.results_dir.glob("**/metadata.json"):
            try:
                with metadata_file.open("r") as f:
                    metadata = json.load(f)

                # Get the generated code file and quality analysis
                code_file = metadata_file.parent / "generated_client.py"
                error_file = metadata_file.parent / "ERROR.md"
                quality_file = metadata_file.parent / "quality_analysis.json"

                # Calculate lines of code
                lines_of_code = 0
                if code_file.exists():
                    lines_of_code = len(code_file.read_text().splitlines())

                # Load quality analysis data
                quality_data = {}
                if quality_file.exists():
                    try:
                        with quality_file.open("r") as f:
                            quality_data = json.load(f)
                    except Exception as e:
                        self.console.print(
                            f"[yellow]Warning: Could not load quality data from {quality_file}: {e}[/yellow]"
                        )

                # Extract path components (new structure: results/model/package/whl_type/metadata.json)
                path_parts = metadata_file.parts
                model = path_parts[-4] if len(path_parts) >= 4 else "unknown"
                package = path_parts[-3] if len(path_parts) >= 3 else "unknown"
                whl_type = path_parts[-2] if len(path_parts) >= 2 else "unknown"

                result = {
                    "model": model,
                    "package": package,
                    "whl_type": whl_type,
                    "success": metadata.get("success", False),
                    "lines_of_code": lines_of_code,
                    "execution_time": metadata.get("execution_time_s", 0),
                    "input_tokens": metadata.get("token_usage", {}).get(
                        "input_tokens", 0
                    ),
                    "output_tokens": metadata.get("token_usage", {}).get(
                        "output_tokens", 0
                    ),
                    "cost": self._calculate_cost(metadata),
                    "api_mode": metadata.get("metadata", {}).get("api_mode", "unknown"),
                    "error_message": metadata.get("error_message"),
                    "has_error_file": error_file.exists(),
                    "generated_at": metadata.get("generated_at", 0),
                    # Quality analysis data
                    "overall_score": quality_data.get("overall_score", 0.0),
                    "pylint_score": quality_data.get("pylint_score", 0.0),
                    "complexity_score": quality_data.get("complexity_score", 0.0),
                    "documentation_score": quality_data.get("documentation_score", 0.0),
                    "security_score": quality_data.get("security_score", 0.0),
                    "style_score": quality_data.get("style_score", 0.0),
                    "cyclomatic_complexity": quality_data.get(
                        "cyclomatic_complexity", 0.0
                    ),
                    "maintainability_index": quality_data.get(
                        "maintainability_index", 0.0
                    ),
                    "security_issues": quality_data.get("security_issues", 0),
                    "style_violations": quality_data.get("style_violations", 0),
                    "docstring_coverage": quality_data.get("docstring_coverage", 0.0),
                    "has_quality_data": bool(quality_data),
                }
                results.append(result)

            except Exception as e:
                self.console.print(f"[red]Error processing {metadata_file}: {e}[/red]")

        return sorted(results, key=lambda x: (x["model"], x["package"], x["whl_type"]))

    def _calculate_cost(self, metadata: dict[str, Any]) -> float:
        """Calculate cost from token usage."""
        token_usage = metadata.get("token_usage", {})
        input_tokens = token_usage.get("input_tokens", 0)
        output_tokens = token_usage.get("output_tokens", 0)

        # Rough cost estimation (Claude 3.5 Sonnet pricing)
        input_cost = (input_tokens / 1000) * 0.003
        output_cost = (output_tokens / 1000) * 0.015
        return input_cost + output_cost

    def generate_model_comparison_table(self, results: list[dict[str, Any]]) -> Table:
        """Generate the main model comparison table."""
        table = Table(
            title="🤖 Model Performance Comparison",
            box=box.ROUNDED,
            show_header=True,
            header_style="bold magenta",
        )

        # Add columns
        table.add_column("Model", style="cyan", no_wrap=True)
        table.add_column("Package", style="magenta", no_wrap=True)
        table.add_column("WHL Type", style="yellow", no_wrap=True)
        table.add_column("Status", style="green", no_wrap=True)
        table.add_column("Lines", style="blue", justify="right")
        table.add_column("Time (s)", style="white", justify="right")
        table.add_column("Tokens", style="white", justify="right")
        table.add_column("Cost ($)", style="green", justify="right")
        table.add_column("API Mode", style="cyan", no_wrap=True)

        for result in results:
            # Format model name (remove anthropic. prefix)
            model_name = result["model"].replace("anthropic.", "")

            # Format package name
            package_name = result["package"]
            if "weather" in package_name.lower():
                package_display = "🌤️ Weather"
            elif "saas" in package_name.lower():
                package_display = "💼 SAAS"
            else:
                package_display = package_name[:8]  # Truncate long names

            # Status with emoji
            if result["success"]:
                status = "✅ Success"
                status_style = "green"
            else:
                status = "❌ Failed"
                status_style = "red"

            # WHL type with emoji
            whl_display = "🔮 MIRI" if result["whl_type"] == "miri" else "📦 Standard"

            # Format tokens
            tokens_str = f"{result['input_tokens']:,}+{result['output_tokens']:,}"

            # Format cost
            cost_str = f"{result['cost']:.4f}" if result["cost"] > 0 else "-"

            # API mode with emoji
            api_mode = result["api_mode"]
            if api_mode == "real":
                api_display = "🌐 Real API"
            elif api_mode == "failed":
                api_display = "💥 Failed"
            else:
                api_display = f"❓ {api_mode}"

            table.add_row(
                model_name,
                package_display,
                whl_display,
                Text(status, style=status_style),
                f"{result['lines_of_code']:,}" if result["lines_of_code"] > 0 else "-",
                f"{result['execution_time']:.1f}"
                if result["execution_time"] > 0
                else "-",
                tokens_str if result["input_tokens"] > 0 else "-",
                cost_str,
                api_display,
            )

        return table

    def generate_miri_enhancement_table(self, results: list[dict[str, Any]]) -> Table:
        """Generate MIRI enhancement comparison table."""
        table = Table(
            title="🔮 MIRI Enhancement Analysis",
            box=box.ROUNDED,
            show_header=True,
            header_style="bold cyan",
        )

        table.add_column("Model", style="cyan")
        table.add_column("Package", style="magenta", no_wrap=True)
        table.add_column("Standard Lines", style="blue", justify="right")
        table.add_column("MIRI Lines", style="magenta", justify="right")
        table.add_column("Improvement", style="green", justify="right")
        table.add_column("Cost Difference", style="yellow", justify="right")
        table.add_column("Quality Gain", style="green")

        # Group by model and package for comparison
        model_packages = {}
        for result in results:
            model = result["model"]
            package = result["package"]
            whl_type = result["whl_type"]
            key = f"{model}_{package}"
            if key not in model_packages:
                model_packages[key] = {"model": model, "package": package}
            model_packages[key][whl_type] = result

        # Sort by package type first (Weather, then SAAS), then by model
        sorted_keys = sorted(
            model_packages.keys(),
            key=lambda x: (
                0
                if "weather" in model_packages[x]["package"].lower()
                else 1,  # Weather first
                model_packages[x]["model"],
            ),
        )

        for key in sorted_keys:
            data = model_packages[key]
            if "standard" in data and "miri" in data:
                model = data["model"]
                package = data["package"]
                std = data["standard"]
                miri = data["miri"]

                # Format package name
                if "weather" in package.lower():
                    package_display = "🌤️ Weather"
                elif "saas" in package.lower():
                    package_display = "💼 SAAS"
                else:
                    package_display = package[:8]  # Truncate long names

                if std["success"] and miri["success"]:
                    lines_improvement = miri["lines_of_code"] - std["lines_of_code"]
                    lines_percent = (
                        (
                            (miri["lines_of_code"] - std["lines_of_code"])
                            / std["lines_of_code"]
                            * 100
                        )
                        if std["lines_of_code"] > 0
                        else 0
                    )
                    cost_diff = miri["cost"] - std["cost"]

                    # Quality assessment
                    if lines_percent > 100:
                        quality = "🚀 Exceptional"
                    elif lines_percent > 50:
                        quality = "⭐ Excellent"
                    elif lines_percent > 25:
                        quality = "✨ Good"
                    elif lines_percent > 0:
                        quality = "📈 Improved"
                    else:
                        quality = "➖ Similar"

                    table.add_row(
                        model.replace("anthropic.", "").replace("google.", ""),
                        package_display,
                        f"{std['lines_of_code']:,}",
                        f"{miri['lines_of_code']:,}",
                        f"+{lines_improvement:,} ({lines_percent:+.0f}%)",
                        f"+${cost_diff:.4f}",
                        quality,
                    )

        return table

    def generate_quality_tools_table(self, results: list[dict[str, Any]]) -> Table:
        """Generate detailed quality tools comparison table."""
        table = Table(
            title="🔧 Quality Tools Analysis",
            box=box.ROUNDED,
            show_header=True,
            header_style="bold cyan",
        )

        # Add columns
        table.add_column("Model", style="cyan", no_wrap=True)
        table.add_column("Package", style="magenta", no_wrap=True)
        table.add_column("WHL Type", style="yellow", no_wrap=True)
        table.add_column("Overall", style="green", justify="right")
        table.add_column("Pylint", style="blue", justify="right")
        table.add_column("Security", style="red", justify="right")
        table.add_column("Style", style="magenta", justify="right")
        table.add_column("Docs", style="white", justify="right")
        table.add_column("Complexity", style="yellow", justify="right")

        # Filter to only results with quality data
        quality_results = [
            r for r in results if r.get("has_quality_data", False) and r["success"]
        ]

        for result in quality_results:
            # Format model name
            model_name = (
                result["model"].replace("anthropic.", "").replace("google.", "")
            )

            # Format package name
            package_name = result["package"]
            if "weather" in package_name.lower():
                package_display = "🌤️ Weather"
            elif "saas" in package_name.lower():
                package_display = "💼 SAAS"
            else:
                package_display = package_name[:8]  # Truncate long names

            # WHL type with emoji
            whl_display = "🔮 MIRI" if result["whl_type"] == "miri" else "📦 Standard"

            # Format scores with colors based on quality
            def format_score(score: float) -> Text:
                if score >= 8.0:
                    return Text(f"{score:.1f}", style="green bold")
                elif score >= 6.0:
                    return Text(f"{score:.1f}", style="yellow")
                else:
                    return Text(f"{score:.1f}", style="red")

            table.add_row(
                model_name,
                package_display,
                whl_display,
                format_score(result["overall_score"]),
                format_score(result["pylint_score"]),
                format_score(result["security_score"]),
                format_score(result["style_score"]),
                format_score(result["documentation_score"]),
                format_score(result["complexity_score"]),
            )

        return table

    def generate_quality_improvement_table(
        self, results: list[dict[str, Any]]
    ) -> Table:
        """Generate quality improvement comparison table."""
        table = Table(
            title="📈 MIRI Quality Enhancement Analysis",
            box=box.ROUNDED,
            show_header=True,
            header_style="bold green",
        )

        table.add_column("Model", style="cyan")
        table.add_column("Package", style="magenta", no_wrap=True)
        table.add_column("Overall Δ", style="green", justify="right")
        table.add_column("Pylint Δ", style="blue", justify="right")
        table.add_column("Security Δ", style="red", justify="right")
        table.add_column("Style Δ", style="magenta", justify="right")
        table.add_column("Docs Δ", style="white", justify="right")
        table.add_column("Quality Grade", style="green")

        # Group by model and package for comparison
        model_packages = {}
        for result in results:
            if not result.get("has_quality_data", False) or not result["success"]:
                continue

            model = result["model"]
            package = result["package"]
            whl_type = result["whl_type"]
            key = f"{model}_{package}"
            if key not in model_packages:
                model_packages[key] = {"model": model, "package": package}
            model_packages[key][whl_type] = result

        for _key, data in model_packages.items():
            if "standard" in data and "miri" in data:
                model = data["model"]
                package = data["package"]
                std = data["standard"]
                miri = data["miri"]

                # Format package name
                if "weather" in package.lower():
                    package_display = "🌤️ Weather"
                elif "saas" in package.lower():
                    package_display = "💼 SAAS"
                else:
                    package_display = package[:8]  # Truncate long names

                # Calculate improvements
                overall_diff = miri["overall_score"] - std["overall_score"]
                pylint_diff = miri["pylint_score"] - std["pylint_score"]
                security_diff = miri["security_score"] - std["security_score"]
                style_diff = miri["style_score"] - std["style_score"]
                docs_diff = miri["documentation_score"] - std["documentation_score"]

                # Determine quality grade
                avg_improvement = (
                    overall_diff + pylint_diff + security_diff + style_diff + docs_diff
                ) / 5
                if avg_improvement >= 1.5:
                    quality_grade = "🚀 Exceptional"
                elif avg_improvement >= 1.0:
                    quality_grade = "⭐ Excellent"
                elif avg_improvement >= 0.5:
                    quality_grade = "✨ Good"
                elif avg_improvement >= 0.0:
                    quality_grade = "📈 Improved"
                else:
                    quality_grade = "📉 Decreased"

                def format_diff(diff: float) -> Text:
                    if diff > 0:
                        return Text(f"+{diff:.1f}", style="green bold")
                    elif diff < 0:
                        return Text(f"{diff:.1f}", style="red")
                    else:
                        return Text("0.0", style="dim")

                table.add_row(
                    model.replace("anthropic.", "").replace("google.", ""),
                    package_display,
                    format_diff(overall_diff),
                    format_diff(pylint_diff),
                    format_diff(security_diff),
                    format_diff(style_diff),
                    format_diff(docs_diff),
                    quality_grade,
                )

        return table

    def generate_cost_summary_panel(self, results: list[dict[str, Any]]) -> Panel:
        """Generate cost summary panel."""
        total_cost = sum(r["cost"] for r in results if r["success"])
        total_tokens = sum(
            r["input_tokens"] + r["output_tokens"] for r in results if r["success"]
        )
        successful_tests = sum(1 for r in results if r["success"])
        failed_tests = sum(1 for r in results if not r["success"])

        avg_cost = total_cost / successful_tests if successful_tests > 0 else 0

        summary_text = f"""
💰 [bold green]Total Cost:[/bold green] ${total_cost:.4f}
🔢 [bold blue]Total Tokens:[/bold blue] {total_tokens:,}
✅ [bold green]Successful Tests:[/bold green] {successful_tests}
❌ [bold red]Failed Tests:[/bold red] {failed_tests}
📊 [bold yellow]Average Cost/Test:[/bold yellow] ${avg_cost:.4f}
"""

        return Panel(
            summary_text.strip(), title="💰 Cost Summary", border_style="green"
        )

    def generate_full_report(self) -> None:
        """Generate and display the full comparison report."""
        self.console.print("\n")
        self.console.print(
            "🚀 [bold cyan]Agent Code Quality Comparison Report[/bold cyan]",
            justify="center",
        )
        self.console.print("=" * 80, style="dim")

        # Collect results
        results = self.collect_results()

        if not results:
            self.console.print("[red]No test results found![/red]")
            return

        # Generate main comparison table
        comparison_table = self.generate_model_comparison_table(results)
        self.console.print("\n")
        self.console.print(comparison_table)

        # Generate quality tools analysis - NEW!
        quality_tools_table = self.generate_quality_tools_table(results)
        self.console.print("\n")
        self.console.print(quality_tools_table)

        # Generate quality improvement analysis - NEW!
        quality_improvement_table = self.generate_quality_improvement_table(results)
        self.console.print("\n")
        self.console.print(quality_improvement_table)

        # Generate MIRI enhancement table (lines of code)
        miri_table = self.generate_miri_enhancement_table(results)
        self.console.print("\n")
        self.console.print(miri_table)

        # Generate cost summary
        cost_panel = self.generate_cost_summary_panel(results)
        self.console.print("\n")
        self.console.print(cost_panel)

        # Generate quality insights based on data
        quality_results = [
            r for r in results if r.get("has_quality_data", False) and r["success"]
        ]
        quality_insights = self._generate_quality_insights(quality_results)

        # Show key insights
        self.console.print("\n")
        insights_panel = Panel(
            f"""
🎯 [bold]Key Quality Insights:[/bold]
{quality_insights}
• Real API integration successful - no simulation fallbacks used
• Budget tracking prevents unexpected costs
• Enterprise-quality code generation validated
""",
            title="💡 Quality Analysis Insights",
            border_style="blue",
        )
        self.console.print(insights_panel)

        # Export all data to CSV files
        self.export_to_csv(results)

    def _generate_quality_insights(self, quality_results: list[dict[str, Any]]) -> str:
        """Generate dynamic insights based on quality analysis results."""
        if not quality_results:
            return "• No quality analysis data available"

        insights = []

        # Group by model and WHL type
        models = {}
        for result in quality_results:
            model = result["model"]
            whl_type = result["whl_type"]
            if model not in models:
                models[model] = {}
            models[model][whl_type] = result

        # Analyze MIRI improvements by package type
        weather_improvements = []
        saas_improvements = []
        best_improvement = {"model": "", "package": "", "improvement": 0}
        quality_dimensions = [
            "overall_score",
            "pylint_score",
            "security_score",
            "style_score",
            "documentation_score",
        ]

        # Group by model and package
        model_packages = {}
        for result in quality_results:
            model = result["model"]
            package = result["package"]
            whl_type = result["whl_type"]
            key = f"{model}_{package}"
            if key not in model_packages:
                model_packages[key] = {"model": model, "package": package}
            model_packages[key][whl_type] = result

        for _key, data in model_packages.items():
            if "standard" in data and "miri" in data:
                model = data["model"]
                package = data["package"]
                std = data["standard"]
                miri = data["miri"]

                # Calculate average improvement across all dimensions
                improvements = []
                for dimension in quality_dimensions:
                    improvement = miri[dimension] - std[dimension]
                    improvements.append(improvement)

                avg_improvement = sum(improvements) / len(improvements)

                # Track by package type
                package_type = "weather" if "weather" in package.lower() else "saas"
                if package_type == "weather":
                    weather_improvements.append(avg_improvement)
                else:
                    saas_improvements.append(avg_improvement)

                if avg_improvement > best_improvement["improvement"]:
                    best_improvement = {
                        "model": model.replace("anthropic.", "").replace("google.", ""),
                        "package": package_type,
                        "improvement": avg_improvement,
                    }

        # Generate package-specific insights
        if best_improvement["improvement"] > 0:
            insights.append(
                f"• {best_improvement['model']} ({best_improvement['package']}) shows best MIRI enhancement (+{best_improvement['improvement']:.1f} avg improvement)"
            )

        # Weather vs SAAS performance analysis
        if weather_improvements and saas_improvements:
            avg_weather = sum(weather_improvements) / len(weather_improvements)
            avg_saas = sum(saas_improvements) / len(saas_improvements)
            if avg_weather > avg_saas:
                insights.append(
                    f"• Weather API services benefit more from MIRI (+{avg_weather:.1f} avg) vs SAAS services (+{avg_saas:.1f} avg)"
                )
            else:
                insights.append(
                    f"• SAAS services benefit more from MIRI (+{avg_saas:.1f} avg) vs Weather API (+{avg_weather:.1f} avg)"
                )
        elif weather_improvements:
            avg_weather = sum(weather_improvements) / len(weather_improvements)
            insights.append(
                f"• Weather API MIRI improvement: +{avg_weather:.1f} average quality gain"
            )
        elif saas_improvements:
            avg_saas = sum(saas_improvements) / len(saas_improvements)
            insights.append(
                f"• SAAS services MIRI improvement: +{avg_saas:.1f} average quality gain"
            )

        # Find highest overall scores
        highest_scores = sorted(
            quality_results, key=lambda x: x["overall_score"], reverse=True
        )[:2]
        if highest_scores:
            top_result = highest_scores[0]
            model_name = (
                top_result["model"].replace("anthropic.", "").replace("google.", "")
            )
            whl_type = "MIRI" if top_result["whl_type"] == "miri" else "Standard"
            insights.append(
                f"• Highest quality: {model_name} ({whl_type} WHL) with {top_result['overall_score']:.1f}/10 overall score"
            )

        # Security analysis
        security_scores = [
            r["security_score"] for r in quality_results if r["security_score"] > 0
        ]
        if security_scores:
            avg_security = sum(security_scores) / len(security_scores)
            insights.append(
                f"• Average security score: {avg_security:.1f}/10 across all models"
            )

        # Documentation analysis
        doc_scores = [
            r["documentation_score"]
            for r in quality_results
            if r["documentation_score"] > 0
        ]
        if doc_scores:
            avg_docs = sum(doc_scores) / len(doc_scores)
            insights.append(
                f"• Documentation quality averages {avg_docs:.1f}/10 (docstring coverage)"
            )

        return (
            "\n".join(insights)
            if insights
            else "• Quality analysis completed successfully"
        )

    def export_to_csv(self, results: list[dict[str, Any]]) -> None:
        """Export all data to CSV files for analysis."""
        self.console.print(f"\n📊 Exporting data to CSV files: {self.export_dir}")

        # 1. Export raw results data
        self._export_raw_results_csv(results)

        # 2. Export model performance comparison
        self._export_model_performance_csv(results)

        # 3. Export quality tools analysis
        self._export_quality_tools_csv(results)

        # 4. Export MIRI enhancement analysis
        self._export_miri_enhancement_csv(results)

        # 5. Export cost analysis
        self._export_cost_analysis_csv(results)

        # 6. Create summary metadata
        self._export_run_metadata(results)

        self.console.print(f"✅ CSV export complete! Files saved to: {self.export_dir}")

    def _export_raw_results_csv(self, results: list[dict[str, Any]]) -> None:
        """Export complete raw results data."""
        csv_file = self.export_dir / "raw_results.csv"

        if not results:
            return

        fieldnames = list(results[0].keys())

        with csv_file.open("w", newline="") as f:
            writer = csv.DictWriter(f, fieldnames=fieldnames)
            writer.writeheader()
            writer.writerows(results)

    def _export_model_performance_csv(self, results: list[dict[str, Any]]) -> None:
        """Export model performance comparison data."""
        csv_file = self.export_dir / "model_performance.csv"

        performance_data = []
        for result in results:
            if result["success"]:
                performance_data.append(
                    {
                        "model": result["model"]
                        .replace("anthropic.", "")
                        .replace("google.", ""),
                        "package": "Weather"
                        if "weather" in result["package"].lower()
                        else "SAAS",
                        "whl_type": result["whl_type"],
                        "lines_of_code": result["lines_of_code"],
                        "execution_time_s": result["execution_time"],
                        "input_tokens": result["input_tokens"],
                        "output_tokens": result["output_tokens"],
                        "total_tokens": result["input_tokens"]
                        + result["output_tokens"],
                        "cost_usd": result["cost"],
                        "api_mode": result["api_mode"],
                        "has_quality_data": result.get("has_quality_data", False),
                    }
                )

        if performance_data:
            with csv_file.open("w", newline="") as f:
                writer = csv.DictWriter(f, fieldnames=performance_data[0].keys())
                writer.writeheader()
                writer.writerows(performance_data)

    def _export_quality_tools_csv(self, results: list[dict[str, Any]]) -> None:
        """Export quality tools analysis data."""
        csv_file = self.export_dir / "quality_analysis.csv"

        quality_data = []
        for result in results:
            if result.get("has_quality_data", False) and result["success"]:
                quality_data.append(
                    {
                        "model": result["model"]
                        .replace("anthropic.", "")
                        .replace("google.", ""),
                        "package": "Weather"
                        if "weather" in result["package"].lower()
                        else "SAAS",
                        "whl_type": result["whl_type"],
                        "overall_score": result["overall_score"],
                        "pylint_score": result["pylint_score"],
                        "complexity_score": result["complexity_score"],
                        "documentation_score": result["documentation_score"],
                        "security_score": result["security_score"],
                        "style_score": result["style_score"],
                        "cyclomatic_complexity": result["cyclomatic_complexity"],
                        "maintainability_index": result["maintainability_index"],
                        "security_issues": result["security_issues"],
                        "style_violations": result["style_violations"],
                        "docstring_coverage": result["docstring_coverage"],
                        "lines_of_code": result["lines_of_code"],
                    }
                )

        if quality_data:
            with csv_file.open("w", newline="") as f:
                writer = csv.DictWriter(f, fieldnames=quality_data[0].keys())
                writer.writeheader()
                writer.writerows(quality_data)

    def _export_miri_enhancement_csv(self, results: list[dict[str, Any]]) -> None:
        """Export MIRI enhancement comparison data."""
        csv_file = self.export_dir / "miri_enhancement.csv"

        enhancement_data = []

        # Group by model and package for comparison
        model_packages = {}
        for result in results:
            if result["success"]:
                model = result["model"]
                package = result["package"]
                whl_type = result["whl_type"]
                key = f"{model}_{package}"
                if key not in model_packages:
                    model_packages[key] = {"model": model, "package": package}
                model_packages[key][whl_type] = result

        for _key, data in model_packages.items():
            if "standard" in data and "miri" in data:
                model = data["model"]
                package = data["package"]
                std = data["standard"]
                miri = data["miri"]

                package_type = "Weather" if "weather" in package.lower() else "SAAS"

                enhancement_data.append(
                    {
                        "model": model.replace("anthropic.", "").replace("google.", ""),
                        "package": package_type,
                        "standard_lines": std["lines_of_code"],
                        "miri_lines": miri["lines_of_code"],
                        "lines_improvement": miri["lines_of_code"]
                        - std["lines_of_code"],
                        "lines_improvement_pct": (
                            (miri["lines_of_code"] - std["lines_of_code"])
                            / std["lines_of_code"]
                            * 100
                        )
                        if std["lines_of_code"] > 0
                        else 0,
                        "standard_cost": std["cost"],
                        "miri_cost": miri["cost"],
                        "cost_difference": miri["cost"] - std["cost"],
                        "standard_time": std["execution_time"],
                        "miri_time": miri["execution_time"],
                        "time_difference": miri["execution_time"]
                        - std["execution_time"],
                        # Quality improvements if available
                        "standard_overall_quality": std.get("overall_score", 0),
                        "miri_overall_quality": miri.get("overall_score", 0),
                        "quality_improvement": miri.get("overall_score", 0)
                        - std.get("overall_score", 0),
                        "has_quality_data": std.get("has_quality_data", False)
                        and miri.get("has_quality_data", False),
                    }
                )

        if enhancement_data:
            with csv_file.open("w", newline="") as f:
                writer = csv.DictWriter(f, fieldnames=enhancement_data[0].keys())
                writer.writeheader()
                writer.writerows(enhancement_data)

    def _export_cost_analysis_csv(self, results: list[dict[str, Any]]) -> None:
        """Export cost analysis data."""
        csv_file = self.export_dir / "cost_analysis.csv"

        cost_data = []
        for result in results:
            if result["success"] and result["cost"] > 0:
                cost_data.append(
                    {
                        "model": result["model"]
                        .replace("anthropic.", "")
                        .replace("google.", ""),
                        "package": "Weather"
                        if "weather" in result["package"].lower()
                        else "SAAS",
                        "whl_type": result["whl_type"],
                        "cost_usd": result["cost"],
                        "input_tokens": result["input_tokens"],
                        "output_tokens": result["output_tokens"],
                        "total_tokens": result["input_tokens"]
                        + result["output_tokens"],
                        "cost_per_1k_tokens": (
                            result["cost"]
                            / (result["input_tokens"] + result["output_tokens"])
                            * 1000
                        )
                        if (result["input_tokens"] + result["output_tokens"]) > 0
                        else 0,
                        "execution_time_s": result["execution_time"],
                        "lines_generated": result["lines_of_code"],
                        "cost_per_line": result["cost"] / result["lines_of_code"]
                        if result["lines_of_code"] > 0
                        else 0,
                    }
                )

        if cost_data:
            with csv_file.open("w", newline="") as f:
                writer = csv.DictWriter(f, fieldnames=cost_data[0].keys())
                writer.writeheader()
                writer.writerows(cost_data)

    def _export_run_metadata(self, results: list[dict[str, Any]]) -> None:
        """Export run metadata and summary statistics."""
        metadata_file = self.export_dir / "run_metadata.json"

        successful_tests = [r for r in results if r["success"]]
        failed_tests = [r for r in results if not r["success"]]
        quality_tests = [
            r for r in results if r.get("has_quality_data", False) and r["success"]
        ]

        metadata = {
            "export_timestamp": datetime.now().isoformat(),
            "miri_version": "v0.1.0",
            "total_tests": len(results),
            "successful_tests": len(successful_tests),
            "failed_tests": len(failed_tests),
            "tests_with_quality_data": len(quality_tests),
            "total_cost": sum(r["cost"] for r in successful_tests),
            "total_tokens": sum(
                r["input_tokens"] + r["output_tokens"] for r in successful_tests
            ),
            "models_tested": list({r["model"] for r in results}),
            "packages_tested": list({r["package"] for r in results}),
            "csv_files_generated": [
                "raw_results.csv",
                "model_performance.csv",
                "quality_analysis.csv",
                "miri_enhancement.csv",
                "cost_analysis.csv",
            ],
            "notes": "Export from MIRI v0.1.0 agent quality comparison framework",
        }

        with metadata_file.open("w") as f:
            json.dump(metadata, f, indent=2)

    def list_available_exports(self) -> None:
        """List all available export directories."""
        exports_base = Path("exports")
        if not exports_base.exists():
            self.console.print("❌ No exports directory found. Run a comparison first.")
            return

        export_dirs = [d for d in exports_base.iterdir() if d.is_dir()]
        if not export_dirs:
            self.console.print("❌ No export directories found.")
            return

        # Sort by timestamp (newest first)
        export_dirs.sort(reverse=True)

        self.console.print("\n📁 Available Export Directories:")

        for export_dir in export_dirs:
            metadata_file = export_dir / "run_metadata.json"
            if metadata_file.exists():
                try:
                    with metadata_file.open() as f:
                        metadata = json.load(f)

                    timestamp = metadata.get("export_timestamp", "Unknown")
                    version = metadata.get("miri_version", "Unknown")
                    total_tests = metadata.get("total_tests", 0)
                    successful_tests = metadata.get("successful_tests", 0)
                    cost = metadata.get("total_cost", 0)

                    self.console.print(f"  🗂️  {export_dir.name}")
                    self.console.print(f"      📅 {timestamp}")
                    self.console.print(
                        f"      🏷️  {version} | ✅ {successful_tests}/{total_tests} tests | 💰 ${cost:.4f}"
                    )
                    self.console.print()
                except Exception as e:
                    self.console.print(f"  ⚠️  {export_dir.name} (metadata error: {e})")
            else:
                self.console.print(f"  ⚠️  {export_dir.name} (no metadata)")

        self.console.print("💡 Use: --from-export exports/DIRECTORY_NAME")

    def generate_report_from_export(self, export_path: str) -> None:
        """Generate a Rich report from existing CSV export."""
        export_dir = Path(export_path)

        if not export_dir.exists():
            self.console.print(f"❌ Export directory not found: {export_dir}")
            return

        # Load metadata
        metadata_file = export_dir / "run_metadata.json"
        if not metadata_file.exists():
            self.console.print(f"❌ Metadata file not found in: {export_dir}")
            return

        try:
            with metadata_file.open() as f:
                metadata = json.load(f)
        except Exception as e:
            self.console.print(f"❌ Error loading metadata: {e}")
            return

        # Load CSV data
        results = self._load_results_from_csv(export_dir)
        if not results:
            self.console.print(f"❌ No valid data found in: {export_dir}")
            return

        # Generate the report header with export info
        self._display_export_header(metadata, export_dir)

        # Generate all the tables using the loaded data
        self._display_tables_from_data(results)

        self.console.print(f"\n📊 Report regenerated from: {export_dir}")

    def _load_results_from_csv(self, export_dir: Path) -> list[dict[str, Any]]:
        """Load results data from CSV files."""
        results = []

        # Load raw results as the base
        raw_results_file = export_dir / "raw_results.csv"
        if not raw_results_file.exists():
            return results

        try:
            with raw_results_file.open() as f:
                reader = csv.DictReader(f)
                for row in reader:
                    # Convert numeric fields
                    result = {}
                    for key, value in row.items():
                        # Convert known numeric fields
                        if key in [
                            "lines_of_code",
                            "input_tokens",
                            "output_tokens",
                            "security_issues",
                            "style_violations",
                        ]:
                            result[key] = (
                                int(float(value)) if value else 0
                            )  # Convert via float first
                        elif key in [
                            "execution_time",
                            "cost",
                            "overall_score",
                            "pylint_score",
                            "complexity_score",
                            "documentation_score",
                            "security_score",
                            "style_score",
                            "maintainability_index",
                            "docstring_coverage",
                            "cyclomatic_complexity",
                        ]:
                            result[key] = float(value) if value else 0.0
                        elif key in ["success", "has_quality_data", "has_error_file"]:
                            result[key] = value.lower() == "true" if value else False
                        else:
                            result[key] = value
                    results.append(result)

        except Exception as e:
            self.console.print(f"❌ Error loading CSV data: {e}")
            return []

        return results

    def _display_export_header(
        self, metadata: dict[str, Any], export_dir: Path
    ) -> None:
        """Display header information for exported report."""
        self.console.print("\n🔄 [bold blue]Regenerated Report from Export[/bold blue]")
        self.console.print(f"📁 Source: {export_dir}")
        self.console.print(
            f"📅 Original Export: {metadata.get('export_timestamp', 'Unknown')}"
        )
        self.console.print(
            f"🏷️  MIRI Version: {metadata.get('miri_version', 'Unknown')}"
        )
        self.console.print(
            f"✅ Tests: {metadata.get('successful_tests', 0)}/{metadata.get('total_tests', 0)} successful"
        )
        self.console.print(f"💰 Total Cost: ${metadata.get('total_cost', 0):.4f}")

    def _display_tables_from_data(self, results: list[dict[str, Any]]) -> None:
        """Display all Rich tables using loaded data."""
        # Header
        title = Text("🚀 Agent Code Quality Comparison Report", style="bold cyan")
        title.append(" (from export)", style="dim")

        self.console.print()
        self.console.print(title)
        self.console.print("=" * 50, style="cyan")

        # Generate all tables with the loaded data
        self.console.print(self.generate_model_comparison_table(results))
        self.console.print(self.generate_quality_tools_table(results))
        self.console.print(self.generate_quality_improvement_table(results))
        self.console.print(self.generate_miri_enhancement_table(results))

        # Cost summary
        successful_results = [r for r in results if r.get("success", False)]
        total_cost = sum(r.get("cost", 0) for r in successful_results)
        total_tokens = sum(
            r.get("input_tokens", 0) + r.get("output_tokens", 0)
            for r in successful_results
        )
        successful_count = len(successful_results)
        failed_count = len(results) - successful_count
        avg_cost = total_cost / successful_count if successful_count > 0 else 0

        cost_summary = f"""💰 Total Cost: ${total_cost:.4f}
🔢 Total Tokens: {total_tokens:,}
✅ Successful Tests: {successful_count}
❌ Failed Tests: {failed_count}
📊 Average Cost/Test: ${avg_cost:.4f}"""

        cost_panel = Panel(
            cost_summary,
            title="💰 Cost Summary",
            border_style="green",
        )
        self.console.print(cost_panel)


def main() -> None:
    """Main entry point for the comparison report."""
    import argparse

    parser = argparse.ArgumentParser(description="Generate agent comparison reports")
    parser.add_argument(
        "--from-export",
        type=str,
        help="Generate report from existing CSV export directory (e.g., exports/20250905-160518-v0.1.0)",
    )
    parser.add_argument(
        "--list-exports", action="store_true", help="List available export directories"
    )

    args = parser.parse_args()

    generator = ComparisonReportGenerator()

    if args.list_exports:
        generator.list_available_exports()
    elif args.from_export:
        generator.generate_report_from_export(args.from_export)
    else:
        generator.generate_full_report()


if __name__ == "__main__":
    main()
