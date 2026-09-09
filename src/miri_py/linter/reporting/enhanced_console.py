"""
Enhanced console reporter with comprehensive violation breakdowns.

Provides detailed, categorized reporting of all violations with proper
organization by PEP standards, categories, and severity levels.
"""

from typing import Any

from rich.console import Console
from rich.panel import Panel
from rich.table import Table

from ..models.results import ExternalToolsResult, LinterReport, StandardWHLResult
from .violation_analyzer import ViolationAnalyzer, ViolationBreakdown


class EnhancedConsoleReporter:
    """Enhanced console reporter with comprehensive violation analysis."""

    def __init__(self, console: Console) -> None:
        """Initialize enhanced console reporter.

        Args:
            console: Rich console instance
        """
        self.console = console
        self.analyzer = ViolationAnalyzer()

    def render_detailed_report(
        self,
        report: LinterReport,
        show_all_violations: bool = True,
        show_category_breakdown: bool = True,
        show_pep_breakdown: bool = True,
    ) -> None:
        """Render detailed report with comprehensive violation analysis.

        Args:
            report: Linter report to render
            show_all_violations: Whether to show all violations (not just top few)
            show_category_breakdown: Whether to show category breakdown
            show_pep_breakdown: Whether to show PEP breakdown
        """
        # Analyze violations
        breakdown = self.analyzer.analyze(report)

        # Render header
        self._render_header(report)

        # Render overall score
        self._render_overall_score(report)

        # Render violation statistics
        if breakdown.total_violations > 0:
            self._render_violation_statistics(breakdown)

        # Render category breakdown
        if show_category_breakdown and breakdown.total_violations > 0:
            self._render_category_breakdown(breakdown)

        # Render PEP breakdown
        if show_pep_breakdown and breakdown.by_pep:
            self._render_pep_breakdown(breakdown)

        # Render layer details
        self._render_layer_details(report, breakdown, show_all_violations)

        # Render improvement suggestions
        self._render_improvement_suggestions(report)

        # Render final status
        self._render_final_status(report)

    def _render_header(self, report: LinterReport) -> None:
        """Render report header with wheel discovery information."""
        header_text = (
            f"MIRI Package Validation Report\n"
            f"📦 Package: {report.package_info.name} v{report.package_info.version}\n"
            f"🕒 Validated: {report.timestamp.strftime('%Y-%m-%d %H:%M:%S')}"
        )

        # Add wheel discovery information if available
        wheel_discovery = report.standard_whl_result.wheel_discovery_result
        wheel_source = report.standard_whl_result.wheel_source

        if wheel_discovery and wheel_discovery.wheel_path:
            wheel_path = wheel_discovery.wheel_path
            if wheel_source:
                header_text += (
                    f"\n📁 Wheel: [dim]{wheel_path}[/dim] ([cyan]{wheel_source}[/cyan])"
                )
            else:
                header_text += f"\n📁 Wheel: [dim]{wheel_path}[/dim]"

        # Check for dist-info status (RED FLAG detection)
        if wheel_discovery and wheel_discovery.dist_info_missing:
            header_text += (
                "\n🚨 [red bold]RED FLAG: Missing .dist-info directory[/red bold]"
            )
        elif wheel_discovery and wheel_discovery.dist_info_path:
            dist_info_path = wheel_discovery.dist_info_path
            header_text += f"\n🗂️  Dist-Info: [dim]{dist_info_path}[/dim]"

        self.console.print(Panel(header_text, style="blue", padding=(1, 2)))

    def _render_overall_score(self, report: LinterReport) -> None:
        """Render overall score panel."""
        score = report.overall_score

        # Determine style based on score
        if score >= 80:
            style = "green"
            stars = "⭐⭐⭐⭐⭐"
        elif score >= 60:
            style = "yellow"
            stars = "⭐⭐⭐⭐"
        elif score >= 40:
            style = "orange3"
            stars = "⭐⭐⭐"
        elif score >= 20:
            style = "red3"
            stars = "⭐⭐"
        else:
            style = "red"
            stars = "⭐"

        score_text = (
            f"OVERALL SCORE: {score:.1f}/100 {stars}\n"
            f"Compliance Level: {report.compliance_level.value.upper()}"
        )

        self.console.print(Panel(score_text, style=style, padding=(1, 2)))

    def _render_violation_statistics(self, breakdown: ViolationBreakdown) -> None:
        """Render violation statistics overview."""

        # Create statistics table
        stats_table = Table(
            title="📊 Violation Statistics",
            show_header=True,
            header_style="bold magenta",
        )
        stats_table.add_column("Metric", style="cyan", width=20)
        stats_table.add_column("Count", justify="right", style="white", width=10)
        stats_table.add_column("Percentage", justify="right", style="dim", width=12)

        total = breakdown.total_violations

        stats_table.add_row("Total Violations", str(total), "100.0%")
        stats_table.add_row(
            "Errors",
            str(breakdown.total_errors),
            f"{(breakdown.total_errors / total * 100):.1f}%" if total > 0 else "0.0%",
        )
        stats_table.add_row(
            "Warnings",
            str(breakdown.total_warnings),
            f"{(breakdown.total_warnings / total * 100):.1f}%" if total > 0 else "0.0%",
        )

        # Add layer breakdown
        stats_table.add_row("", "", "")  # Separator
        for layer, violations in breakdown.by_layer.items():
            if violations:
                layer_name = {
                    "standard": "Standard WHL",
                    "miri": "MIRI Compliance",
                    "quality": "Quality Assessment",
                    "practices": "Best Practices",
                }.get(layer, layer.title())

                stats_table.add_row(
                    layer_name,
                    str(len(violations)),
                    f"{(len(violations) / total * 100):.1f}%" if total > 0 else "0.0%",
                )

        self.console.print(stats_table)
        self.console.print()

    def _render_category_breakdown(self, breakdown: ViolationBreakdown) -> None:
        """Render breakdown by violation categories."""

        # Get top categories
        top_categories = breakdown.get_top_categories(limit=10)

        if not top_categories:
            return

        # Create category table
        cat_table = Table(
            title="🏷️ Violations by Category",
            show_header=True,
            header_style="bold magenta",
        )
        cat_table.add_column("Category", style="cyan", width=30)
        cat_table.add_column("Total", justify="right", style="white", width=8)
        cat_table.add_column("Errors", justify="right", style="red", width=8)
        cat_table.add_column("Warnings", justify="right", style="yellow", width=8)
        cat_table.add_column("Examples", style="dim", width=40)

        for cat_stats in top_categories:
            # Get example violations (first 2)
            examples = []
            for violation in cat_stats.violations[:2]:
                if violation.code:
                    examples.append(f"[{violation.code}]")
                else:
                    # Truncate long messages
                    msg = (
                        violation.message[:30] + "..."
                        if len(violation.message) > 30
                        else violation.message
                    )
                    examples.append(msg)

            examples_text = ", ".join(examples)
            if len(cat_stats.violations) > 2:
                examples_text += f" (+{len(cat_stats.violations) - 2} more)"

            cat_table.add_row(
                cat_stats.display_name,
                str(cat_stats.total_count),
                str(cat_stats.error_count),
                str(cat_stats.warning_count),
                examples_text,
            )

        self.console.print(cat_table)
        self.console.print()

    def _render_pep_breakdown(self, breakdown: ViolationBreakdown) -> None:
        """Render breakdown by PEP standards."""

        if not breakdown.by_pep:
            return

        # Create PEP table
        pep_table = Table(
            title="📋 Violations by PEP Standard",
            show_header=True,
            header_style="bold magenta",
        )
        pep_table.add_column("PEP Standard", style="cyan", width=20)
        pep_table.add_column("Count", justify="right", style="white", width=8)
        pep_table.add_column("Description", style="dim", width=50)

        # PEP descriptions
        pep_descriptions = {
            "PEP 427": "Wheel Binary Package Format",
            "PEP 440": "Version Identification and Dependency Specification",
            "PEP 508": "Dependency Specification for Python Software Packages",
            "PEP 517": "A build-system independent format for source trees",
            "PEP 518": "Specifying Minimum Build System Requirements",
            "PEP 566": "Metadata for Python Software Packages 2.1",
            "PEP 621": "Storing project metadata in pyproject.toml",
            "PEP 639": "Improving License Clarity with Better Package Metadata",
        }

        # Sort by PEP number
        sorted_peps = sorted(breakdown.by_pep.items(), key=lambda x: x[0])

        for pep_num, violations in sorted_peps:
            description = pep_descriptions.get(pep_num, "")
            pep_table.add_row(pep_num, str(len(violations)), description)

        self.console.print(pep_table)
        self.console.print()

    def _render_layer_details(
        self,
        report: LinterReport,
        breakdown: ViolationBreakdown,
        show_all_violations: bool,
    ) -> None:
        """Render detailed layer information."""

        layers = [
            ("Standard WHL Compliance", report.standard_whl_result, "standard"),
            ("MIRI Standard Compliance", report.miri_compliance_result, "miri"),
            ("SDK Quality Assessment", report.quality_assessment_result, "quality"),
            ("Best Practices", report.best_practices_result, "practices"),
        ]

        for layer_name, layer_result, layer_key in layers:
            self._render_layer_panel(
                layer_name, layer_result, breakdown, layer_key, show_all_violations
            )

    def _render_layer_panel(
        self,
        layer_name: str,
        layer_result: Any,
        breakdown: ViolationBreakdown,
        layer_key: str,
        show_all_violations: bool,
    ) -> None:
        """Render individual layer panel with violations."""

        # Determine panel style
        if layer_result.is_valid:
            style = "green"
            status = "✅"
        else:
            style = "red"
            status = "❌"

        # Build content
        content_lines = [f"{status} Score: {layer_result.score:.1f}/100"]

        # Get layer violations from breakdown
        layer_violations = breakdown.by_layer.get(layer_key, [])

        if layer_violations:
            content_lines.append("")

            # Group by severity
            errors = [v for v in layer_violations if v.severity == "error"]
            warnings = [v for v in layer_violations if v.severity == "warning"]

            if errors:
                content_lines.append("Errors:")
                for error in errors[: 10 if not show_all_violations else None]:
                    content_lines.append(f"  • {error.message}")

                if not show_all_violations and len(errors) > 10:
                    content_lines.append(f"  • (+{len(errors) - 10} more errors)")

            if warnings:
                if errors:
                    content_lines.append("")
                content_lines.append("Warnings:")
                for warning in warnings[: 10 if not show_all_violations else None]:
                    content_lines.append(f"  • {warning.message}")

                if not show_all_violations and len(warnings) > 10:
                    content_lines.append(f"  • (+{len(warnings) - 10} more warnings)")

        # Add wheel discovery information for Standard WHL layer
        if layer_name == "Standard WHL Compliance" and hasattr(
            layer_result, "wheel_discovery_result"
        ):
            wheel_discovery_content = self._render_wheel_discovery_results(layer_result)
            if wheel_discovery_content:
                content_lines.append("")
                content_lines.extend(wheel_discovery_content)

        # Add external tool integration results for Standard WHL layer
        if layer_name == "Standard WHL Compliance" and hasattr(
            layer_result, "twine_check_result"
        ):
            integration_content = self._render_integration_results(layer_result)
            if integration_content:
                content_lines.append("")
                content_lines.extend(integration_content)

        content = "\n".join(content_lines)

        self.console.print(
            Panel(content, title=layer_name, style=style, padding=(1, 2))
        )

    def _render_improvement_suggestions(self, report: LinterReport) -> None:
        """Render improvement suggestions."""

        if not report.improvement_suggestions:
            return

        suggestions_text = "\n".join(
            f"• {suggestion}" for suggestion in report.improvement_suggestions[:10]
        )

        if len(report.improvement_suggestions) > 10:
            suggestions_text += (
                f"\n• (+{len(report.improvement_suggestions) - 10} more suggestions)"
            )

        self.console.print(
            Panel(
                suggestions_text,
                title="💡 Top Improvement Suggestions",
                style="blue",
                padding=(1, 2),
            )
        )

    def _render_final_status(self, report: LinterReport) -> None:
        """Render final validation status."""

        total_errors = report.total_errors

        if total_errors == 0:
            status_text = "✅ Package validation passed"
            style = "green"
        else:
            status_text = f"❌ Package validation failed with {total_errors} errors"
            style = "red"

        self.console.print(f"\n[{style}]{status_text}[/{style}]")

    def _render_integration_results(
        self, layer_result: ExternalToolsResult
    ) -> list[str]:
        """Render integration tool results for Standard WHL layer.

        Args:
            layer_result: StandardWHLResult with integration tool results

        Returns:
            List of formatted strings with integration results
        """
        content_lines: list[str] = []

        # Integration tools to check
        integrations = [
            ("check-wheel-contents", layer_result.check_wheel_contents_result, "🔍"),
            ("twine check", layer_result.twine_check_result, "📦"),
            ("pydistcheck", layer_result.pydistcheck_result, "🔎"),
            ("pyroma", layer_result.pyroma_result, "⭐"),
        ]

        content_lines.append("🔧 External Tool Results:")
        content_lines.append("")

        # Show each tool's results in separate sections
        available_tools_count = 0
        passed_tools_count = 0

        for tool_name, result, icon in integrations:
            if result is not None:
                available_tools_count += 1

                # Check if tool is available or not
                available = result.available
                passed = result.passed

                if available is False:
                    # Tool not available (e.g., for installed packages)
                    status_icon = "⚠️"
                    content_lines.append(
                        f"{icon} {tool_name}: {status_icon} Not Available"
                    )

                    # Show reason and suggestion
                    reason = result.reason or "Tool not available"
                    suggestion = result.suggestion
                    content_lines.append(f"  • {reason}")
                    if suggestion:
                        content_lines.append(f"  • 💡 {suggestion}")

                elif passed is None:
                    # Tool available but not run (shouldn't happen normally)
                    status_icon = "❓"
                    content_lines.append(f"{icon} {tool_name}: {status_icon} Not Run")

                else:
                    # Normal tool result
                    status_icon = "✅" if passed else "❌"
                    status_text = "PASSED" if passed else "FAILED"

                    content_lines.append(
                        f"{icon} {tool_name}: {status_icon} {status_text}"
                    )

                    if passed:
                        passed_tools_count += 1

                    # Add issues if any
                    issues = result.issues
                    if issues and available is not False:
                        # Show first 3 issues for each tool
                        for issue in issues[:3]:
                            content_lines.append(f"  • {issue}")
                        if len(issues) > 3:
                            content_lines.append(
                                f"  • ... and {len(issues) - 3} more issues"
                            )
                    elif passed and not issues:
                        # Show success message for passed tools
                        content_lines.append("  • No issues found")

                content_lines.append("")  # Add spacing between tools

        # Show missing tools
        missing_tools = []
        tool_installs = {
            "check-wheel-contents": "pip install check-wheel-contents",
            "twine check": "pip install twine",
            "pydistcheck": "pip install pydistcheck",
            "pyroma": "pip install pyroma",
        }

        for tool_name, result, icon in integrations:
            if result is None:
                install_cmd = tool_installs.get(tool_name, f"pip install {tool_name}")
                missing_tools.append(f"  {icon} {tool_name}: {install_cmd}")

        if missing_tools:
            content_lines.append("📥 Missing Tools (install for more checks):")
            content_lines.extend(missing_tools)
            content_lines.append("")

        # Summary
        if available_tools_count > 0:
            content_lines.append(
                f"Summary: {passed_tools_count}/{available_tools_count} tools passed"
            )
        else:
            # No tools available at all
            content_lines.append("⚠️  No external validation tools available")
            content_lines.append("Install tools for enhanced validation:")
            content_lines.append(
                "  pip install twine pyroma pydistcheck check-wheel-contents"
            )

        return content_lines

    def _render_wheel_discovery_results(
        self, layer_result: StandardWHLResult
    ) -> list[str]:
        """Render wheel discovery results for Standard WHL layer.

        Args:
            layer_result: StandardWHLResult with wheel discovery information

        Returns:
            List of formatted strings with wheel discovery results
        """
        content_lines: list[str] = []

        if not hasattr(layer_result, "wheel_discovery_result"):
            return content_lines

        wheel_discovery = layer_result.wheel_discovery_result
        wheel_source = layer_result.wheel_source

        if not wheel_discovery and not wheel_source:
            return content_lines

        content_lines.append("🔍 Wheel Discovery Results:")
        content_lines.append("")

        # Show wheel source information
        if wheel_source:
            if wheel_source == "provided":
                content_lines.append(
                    "📁 Wheel Source: [green]Direct wheel file provided[/green]"
                )
            elif wheel_source == "cache":
                content_lines.append(
                    "💾 Wheel Source: [green]Found in pip cache[/green]"
                )
            elif wheel_source == "download":
                content_lines.append(
                    "⬇️  Wheel Source: [green]Downloaded from PyPI[/green]"
                )
            else:
                content_lines.append(f"📦 Wheel Source: {wheel_source}")

        # Show discovery details
        if wheel_discovery and isinstance(wheel_discovery, dict):
            if "wheel_path" in wheel_discovery:
                wheel_path = wheel_discovery["wheel_path"]
                content_lines.append(f"📍 Wheel Path: {wheel_path}")

            if (
                "package_name" in wheel_discovery
                and "package_version" in wheel_discovery
            ):
                package_name = wheel_discovery["package_name"]
                package_version = wheel_discovery["package_version"]
                content_lines.append(f"📋 Package: {package_name} v{package_version}")

            # Show dist-info status
            if "dist_info_missing" in wheel_discovery:
                dist_info_missing = wheel_discovery["dist_info_missing"]
                if dist_info_missing:
                    content_lines.append(
                        "🚨 [red]RED FLAG: Missing .dist-info directory[/red]"
                    )
                    content_lines.append(
                        "   This severely impacts agent discoverability"
                    )
                else:
                    content_lines.append("✅ [green].dist-info directory found[/green]")

            # Show any errors or warnings
            if "error" in wheel_discovery and wheel_discovery["error"]:
                content_lines.append(f"❌ Error: {wheel_discovery['error']}")

            # Show cleanup information
            if (
                "cleanup_needed" in wheel_discovery
                and wheel_discovery["cleanup_needed"]
            ):
                content_lines.append(
                    "🧹 Temporary wheel will be cleaned up after validation"
                )

        return content_lines
