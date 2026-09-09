"""
Enhanced console reporter with comprehensive violation breakdowns.

Provides detailed, categorized reporting of all violations with proper
organization by PEP standards, categories, and severity levels.
"""

from typing import Any, Final

from pydantic import BaseModel, ConfigDict
from rich.console import Console
from rich.panel import Panel
from rich.table import Table

from ..integrations import ExternalToolResult
from ..models.layers import ExternalToolsResult, StandardWHLResult
from ..models.report import LinterReport
from .console_display import (
    ELLIPSIS,
    MAX_SHOWN_CATEGORY_EXAMPLES,
    MAX_SHOWN_ERRORS,
    MAX_SHOWN_SUGGESTIONS,
    MAX_SHOWN_TOOL_ISSUES,
    MAX_SHOWN_WARNINGS,
    STANDARD_WHL_LAYER,
    ScoreBand,
    _severity_block,
    overflow,
    shortened,
)
from .violation_analyzer import (
    SEVERITY_ERROR,
    SEVERITY_WARNING,
    ViolationAnalyzer,
    ViolationBreakdown,
)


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
        if wheel_discovery and wheel_discovery.has_red_flag():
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

        band = ScoreBand.for_score(score)
        style = band.style
        stars = band.stars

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
                    examples.append(shortened(violation.message))

            examples_text = ", ".join(examples)
            hidden = overflow(len(cat_stats.violations), MAX_SHOWN_CATEGORY_EXAMPLES)
            if hidden:
                examples_text += f" (+{hidden} more)"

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

            # Two near-identical blocks, each spelling its limit three
            # times and its severity as a bare string.
            errors = [v for v in layer_violations if v.severity == SEVERITY_ERROR]
            warnings = [v for v in layer_violations if v.severity == SEVERITY_WARNING]

            content_lines.extend(
                _severity_block(
                    errors, "Errors:", "errors", MAX_SHOWN_ERRORS, show_all_violations
                )
            )
            warning_lines = _severity_block(
                warnings,
                "Warnings:",
                "warnings",
                MAX_SHOWN_WARNINGS,
                show_all_violations,
            )
            if warning_lines and errors:
                content_lines.append("")
            content_lines.extend(warning_lines)

        # Add wheel discovery information for Standard WHL layer
        # `StandardWHLResult` declares both of the fields these two
        # blocks guarded on, so the `hasattr` checks were always true.
        if layer_name == STANDARD_WHL_LAYER:
            wheel_discovery_content = self._render_wheel_discovery_results(layer_result)
            if wheel_discovery_content:
                content_lines.append("")
                content_lines.extend(wheel_discovery_content)

        # Add external tool integration results for Standard WHL layer
        if layer_name == STANDARD_WHL_LAYER:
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
            f"• {suggestion}"
            for suggestion in report.improvement_suggestions[:MAX_SHOWN_SUGGESTIONS]
        )

        hidden = overflow(len(report.improvement_suggestions), MAX_SHOWN_SUGGESTIONS)
        if hidden:
            suggestions_text += f"\n• (+{hidden} more suggestions)"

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
        pairs = list(
            zip(
                INTEGRATION_TOOLS,
                (
                    layer_result.check_wheel_contents_result,
                    layer_result.twine_check_result,
                    layer_result.pydistcheck_result,
                    layer_result.pyroma_result,
                ),
                strict=True,
            )
        )
        reported = [(tool, result) for tool, result in pairs if result is not None]
        missing = [tool for tool, result in pairs if result is None]

        content_lines = ["🔧 External Tool Results:", ""]

        for tool, result in reported:
            content_lines.extend(_render_tool(tool, result))
            content_lines.append("")

        if missing:
            content_lines.append("📥 Missing Tools (install for more checks):")
            content_lines.extend(
                f"  {tool.icon} {tool.label}: {tool.install_command}"
                for tool in missing
            )
            content_lines.append("")

        content_lines.extend(_render_tool_summary(reported))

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

        # `StandardWHLResult` declares `wheel_discovery_result`, so the
        # `hasattr` guard that stood here was always true.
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

        # `wheel_discovery` is a WheelDiscoverySummary. The block that
        # stood here guarded on `isinstance(wheel_discovery, dict)`,
        # which a model never satisfies, so none of this was ever
        # printed — the wheel path, the package identity and the
        # dist-info red flag were all silently skipped on every run.
        #
        # It also read `error` and `cleanup_needed`, which are not
        # fields on the summary at all; they were keys of a dict shape
        # this stopped being some time ago.
        if wheel_discovery:
            if wheel_discovery.wheel_path:
                content_lines.append(f"📍 Wheel Path: {wheel_discovery.wheel_path}")

            if wheel_discovery.package_name and wheel_discovery.package_version:
                content_lines.append(
                    f"📋 Package: {wheel_discovery.package_name} "
                    f"v{wheel_discovery.package_version}"
                )

            if wheel_discovery.has_red_flag():
                content_lines.append(
                    "🚨 [red]RED FLAG: Missing .dist-info directory[/red]"
                )
                content_lines.append("   This severely impacts agent discoverability")
            else:
                content_lines.append("✅ [green].dist-info directory found[/green]")

        return content_lines


class IntegrationTool(BaseModel):
    """One external packaging tool, as the report presents it.

    The four tools were spelled twice in `_render_integration_results`:
    once as `(label, result, icon)` tuples and once as a
    `{label: install command}` dict, joined by matching the display
    label. A label edited in one and not the other silently loses the
    install hint — `.get(label, f"pip install {label}")` covered for it,
    so the divergence would have printed `pip install twine check`,
    which is not a command.

    Attributes:
        label: The tool's name, as printed.
        icon: The glyph beside it.
        install_command: How to get it.
    """

    model_config = ConfigDict(frozen=True)

    label: str
    icon: str
    install_command: str


# In the order the report lists them, which is the order
# `_render_integration_results` reads the result fields.
INTEGRATION_TOOLS: Final[tuple[IntegrationTool, ...]] = (
    IntegrationTool(
        label="check-wheel-contents",
        icon="🔍",
        install_command="pip install check-wheel-contents",
    ),
    IntegrationTool(
        label="twine check", icon="📦", install_command="pip install twine"
    ),
    IntegrationTool(
        label="pydistcheck", icon="🔎", install_command="pip install pydistcheck"
    ),
    IntegrationTool(label="pyroma", icon="⭐", install_command="pip install pyroma"),
)

STATUS_UNAVAILABLE: Final[str] = "⚠️"
STATUS_NOT_RUN: Final[str] = "❓"
STATUS_PASSED: Final[str] = "✅"
STATUS_FAILED: Final[str] = "❌"

DEFAULT_UNAVAILABLE_REASON: Final[str] = "Tool not available"

NO_TOOLS_AVAILABLE: Final[tuple[str, ...]] = (
    "⚠️  No external validation tools available",
    "Install tools for enhanced validation:",
    "  pip install twine pyroma pydistcheck check-wheel-contents",
)


def _render_tool(tool: IntegrationTool, result: ExternalToolResult) -> list[str]:
    """One tool's block in the report.

    Args:
        tool: Which tool.
        result: What it reported.

    Returns:
        Its lines, without the blank separator.
    """
    if result.available is False:
        lines = [
            f"{tool.icon} {tool.label}: {STATUS_UNAVAILABLE} Not Available",
            f"  • {result.reason or DEFAULT_UNAVAILABLE_REASON}",
        ]
        if result.suggestion:
            lines.append(f"  • 💡 {result.suggestion}")
        return lines

    if result.passed is None:
        return [f"{tool.icon} {tool.label}: {STATUS_NOT_RUN} Not Run"]

    status_icon = STATUS_PASSED if result.passed else STATUS_FAILED
    status_text = "PASSED" if result.passed else "FAILED"

    return [
        f"{tool.icon} {tool.label}: {status_icon} {status_text}",
        *_render_tool_issues(result),
    ]


def _render_tool_issues(result: ExternalToolResult) -> list[str]:
    """The issue lines under a tool that ran.

    Args:
        result: What the tool reported.

    Returns:
        Up to `MAX_SHOWN_TOOL_ISSUES` issues with an overflow note, or
        a success line for a tool that passed with none.
    """
    issues = result.issues
    if issues:
        lines = [f"  • {issue}" for issue in issues[:MAX_SHOWN_TOOL_ISSUES]]
        hidden = overflow(len(issues), MAX_SHOWN_TOOL_ISSUES)
        if hidden:
            lines.append(f"  • {ELLIPSIS} and {hidden} more issues")
        return lines

    return ["  • No issues found"] if result.passed else []


def _render_tool_summary(
    reported: list[tuple[IntegrationTool, ExternalToolResult]],
) -> list[str]:
    """The tally that closes the section.

    Args:
        reported: Every tool that returned a result, available or not.

    Returns:
        The summary line, or the install advice when nothing reported.
    """
    if not reported:
        return list(NO_TOOLS_AVAILABLE)

    passed = sum(
        1 for _, result in reported if result.available is not False and result.passed
    )
    return [f"Summary: {passed}/{len(reported)} tools passed"]
