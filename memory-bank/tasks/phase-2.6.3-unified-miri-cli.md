# Phase 2.6.3: Unified MIRI CLI Architecture

**Status**: 🚧 IN PROGRESS (95% Complete)  
**Priority**: HIGH  
**Estimated Duration**: 1 week  
**Dependencies**: Phase 2.6.2 (SAAS Enhancement & v0.2.0) ✅ COMPLETE

## Overview

Create a unified `miri` CLI command structure that consolidates all MIRI tools under a single, intuitive interface. This addresses the current fragmentation where different MIRI capabilities are scattered across different tools and frameworks.

## Current State Analysis

### **Current CLI Structure (Fragmented)**
```bash
# Linting and validation
poetry run python -m miri_py.cli.lint
poetry run python -m miri_py.cli.validate

# Agent quality comparison (separate framework)
cd validation-frameworks/agent-code-quality/
poetry run python cli/comparison_report.py

# Individual tools scattered across different modules
python -m miri_py.cli.generate
python -m miri_py.cli.build
```

### **Problems with Current Approach**
- ❌ **Inconsistent entry points**: Different commands in different locations
- ❌ **No unified namespace**: Hard to discover all MIRI capabilities
- ❌ **Complex paths**: Users need to know internal module structure
- ❌ **Poor discoverability**: No single help command showing all options

## Proposed Unified CLI Structure

### **New Unified `miri` Command Structure**
```bash
# Core validation and linting
miri lint <package>              # MIRI linter (existing functionality)
miri validate <package>          # Package validation (existing)
miri check <package>             # Quick health check

# Quality analysis and comparison  
miri analyze-code <package>      # NEW: Code quality analysis
miri compare-agents <config>     # NEW: Agent quality comparison
miri quality-report <results>    # NEW: Generate quality reports

# Metadata and generation
miri generate <package>          # Generate MIRI metadata
miri build <package>             # Build MIRI-enhanced wheels
miri init <package>              # Initialize MIRI in project

# Maintenance and utilities
miri upgrade-metadata <package>  # Upgrade metadata to latest version
miri doctor                      # System health and setup check
miri version                     # Show MIRI version and components
```

## Implementation Plan

### **Phase 2.6.3.1: Core CLI Infrastructure**

#### **1. Unified CLI Entry Point**
```python
# src/miri_py/cli/main.py
import click
from rich.console import Console
from rich.table import Table

from .commands import (
    lint, validate, check,           # Validation commands
    analyze, compare, report,        # Quality commands  
    generate, build, init,           # Generation commands
    upgrade, doctor, version         # Maintenance commands
)

@click.group()
@click.version_option(version="0.2.0", prog_name="miri")
@click.pass_context
def miri(ctx):
    """🤖 MIRI - Machine-Readable Interface for Python Packages
    
    Unified toolkit for AI-ready Python package development and validation.
    """
    ctx.ensure_object(dict)
    ctx.obj["CONSOLE"] = Console()

# Add command groups
miri.add_command(lint.lint)
miri.add_command(validate.validate) 
miri.add_command(check.check)
miri.add_command(analyze.analyze_code)
miri.add_command(compare.compare_agents)
miri.add_command(report.quality_report)
miri.add_command(generate.generate)
miri.add_command(build.build)
miri.add_command(init.init)
miri.add_command(upgrade.upgrade_metadata)
miri.add_command(doctor.doctor)
miri.add_command(version.version)

if __name__ == "__main__":
    miri()
```

#### **2. Command Categories with Rich Help**
```python
# Enhanced help display with categorized commands
@miri.command()
@click.pass_context  
def help_extended(ctx):
    """Show detailed help with command categories."""
    console = ctx.obj["CONSOLE"]
    
    console.print("🤖 [bold cyan]MIRI - Machine-Readable Interface[/bold cyan]")
    console.print("")
    
    # Create categorized help table
    table = Table(show_header=True, header_style="bold magenta")
    table.add_column("Category", style="cyan", no_wrap=True)
    table.add_column("Commands", style="white")
    table.add_column("Description", style="dim")
    
    table.add_row(
        "🔍 Validation", 
        "lint, validate, check",
        "Package validation and compliance checking"
    )
    table.add_row(
        "📊 Quality Analysis",
        "analyze-code, compare-agents, quality-report", 
        "Code quality analysis and agent comparison"
    )
    table.add_row(
        "🛠️ Generation",
        "generate, build, init",
        "MIRI metadata generation and wheel building"
    )
    table.add_row(
        "🔧 Maintenance", 
        "upgrade-metadata, doctor, version",
        "Maintenance and system utilities"
    )
    
    console.print(table)
```

### **Phase 2.6.3.2: Quality Analysis Commands**

#### **1. Code Analysis Command**
```python
# src/miri_py/cli/commands/analyze.py
@click.command("analyze-code")
@click.argument("package_path", type=click.Path(exists=True))
@click.option("--output", "-o", type=click.Path(), help="Output file for results")
@click.option("--format", type=click.Choice(["json", "yaml", "table"]), default="table")
@click.option("--tools", multiple=True, help="Specific tools to run (pylint, mypy, etc)")
@click.pass_context
def analyze_code(ctx, package_path, output, format, tools):
    """Analyze code quality using multiple tools.
    
    Runs comprehensive code analysis including:
    - Pylint (code quality)
    - MyPy (type checking) 
    - Ruff (style and errors)
    - Bandit (security)
    - Radon (complexity)
    
    Example:
        miri analyze-code ./my-package --format json --output results.json
    """
    console = ctx.obj["CONSOLE"]
    
    from miri_py.analysis.quality_analyzer import QualityAnalyzer
    
    console.print(f"🔍 Analyzing code quality: {package_path}")
    
    analyzer = QualityAnalyzer()
    results = analyzer.analyze_package(Path(package_path), tools=tools)
    
    if format == "table":
        display_quality_table(console, results)
    elif output:
        save_results(results, output, format)
    
    return results
```

#### **2. Agent Comparison Command**
```python
# src/miri_py/cli/commands/compare.py
@click.command("compare-agents")
@click.option("--config", "-c", type=click.Path(exists=True), help="Comparison configuration file")
@click.option("--models", multiple=True, help="AI models to test")
@click.option("--packages", multiple=True, help="Packages to test against")
@click.option("--output-dir", type=click.Path(), default="./miri-comparison-results")
@click.pass_context
def compare_agents(ctx, config, models, packages, output_dir):
    """Compare AI agent performance on MIRI vs standard packages.
    
    Runs comprehensive agent testing comparing:
    - Standard wheel performance
    - MIRI-enhanced wheel performance 
    - Quality metrics across multiple models
    
    Example:
        miri compare-agents --models claude-3.5-sonnet --packages weather-api,saas-app
    """
    console = ctx.obj["CONSOLE"]
    
    from miri_py.agents.comparison_framework import AgentComparisonFramework
    
    console.print("🤖 Starting agent comparison analysis...")
    
    framework = AgentComparisonFramework(output_dir=output_dir)
    results = framework.run_comparison(
        models=models or ["claude-3.5-sonnet"],
        packages=packages or ["weather-api", "saas-app"],
        config_file=config
    )
    
    console.print(f"✅ Comparison complete! Results saved to: {output_dir}")
    return results
```

#### **3. Quality Report Command**
```python
# src/miri_py/cli/commands/report.py
@click.command("quality-report") 
@click.argument("results_dir", type=click.Path(exists=True))
@click.option("--format", type=click.Choice(["rich", "html", "pdf"]), default="rich")
@click.option("--output", "-o", type=click.Path(), help="Output file")
@click.option("--compare-versions", help="Compare with previous version results")
@click.pass_context
def quality_report(ctx, results_dir, format, output, compare_versions):
    """Generate comprehensive quality reports from analysis results.
    
    Creates beautiful reports from:
    - Code quality analysis results
    - Agent comparison data
    - Version-to-version comparisons
    
    Example:
        miri quality-report ./results --format html --output report.html
        miri quality-report ./results --compare-versions v0.1.0
    """
    console = ctx.obj["CONSOLE"]
    
    from miri_py.reporting.report_generator import ReportGenerator
    
    console.print(f"📊 Generating quality report from: {results_dir}")
    
    generator = ReportGenerator(console=console)
    report = generator.generate_report(
        results_dir=Path(results_dir),
        format=format,
        output_file=output,
        compare_with=compare_versions
    )
    
    if format == "rich":
        generator.display_rich_report(report)
    
    console.print("✅ Report generation complete!")
    return report
```

### **Phase 2.6.3.3: Integration with Existing Tools**

#### **1. Migrate Existing Commands**
```python
# Move existing CLI commands to new structure
# src/miri_py/cli/commands/lint.py (enhanced existing)
# src/miri_py/cli/commands/validate.py (enhanced existing)  
# src/miri_py/cli/commands/generate.py (enhanced existing)
# src/miri_py/cli/commands/build.py (enhanced existing)
```

#### **2. New Utility Commands**
```python
# src/miri_py/cli/commands/doctor.py
@click.command()
@click.pass_context
def doctor(ctx):
    """Check MIRI system health and configuration.
    
    Validates:
    - MIRI installation and dependencies
    - External tool availability (pylint, mypy, etc)
    - Configuration file validity
    - Version compatibility
    """
    console = ctx.obj["CONSOLE"]
    
    from miri_py.diagnostics.system_check import SystemDiagnostics
    
    console.print("🏥 Running MIRI system diagnostics...")
    
    diagnostics = SystemDiagnostics()
    results = diagnostics.run_full_check()
    
    diagnostics.display_results(console, results)
    
    if results.is_healthy:
        console.print("✅ [green]MIRI system is healthy![/green]")
    else:
        console.print("❌ [red]Issues found. See details above.[/red]")
        
    return results.is_healthy

# src/miri_py/cli/commands/upgrade.py
@click.command("upgrade-metadata")
@click.argument("package_path", type=click.Path(exists=True))
@click.option("--target-version", default="0.2.0", help="Target MIRI version")
@click.option("--backup", is_flag=True, help="Create backup before upgrade")
@click.pass_context
def upgrade_metadata(ctx, package_path, target_version, backup):
    """Upgrade MIRI metadata to latest version.
    
    Handles:
    - Schema migrations
    - Breaking change updates  
    - Backward compatibility
    - Validation after upgrade
    """
    console = ctx.obj["CONSOLE"]
    
    from miri_py.upgrades.metadata_upgrader import MetadataUpgrader
    
    console.print(f"⬆️ Upgrading MIRI metadata to v{target_version}")
    
    upgrader = MetadataUpgrader(console=console)
    success = upgrader.upgrade_package(
        package_path=Path(package_path),
        target_version=target_version,
        create_backup=backup
    )
    
    if success:
        console.print("✅ [green]Metadata upgrade successful![/green]")
    else:
        console.print("❌ [red]Upgrade failed. Check output above.[/red]")
        
    return success
```

### **Phase 2.6.3.4: Console Script Configuration**

#### **1. Poetry Console Scripts**
```toml
# pyproject.toml
[tool.poetry.scripts]
miri = "miri_py.cli.main:miri"

# This enables:
# $ miri --help
# $ miri analyze-code ./package
# $ miri compare-agents --models claude-3.5-sonnet
```

#### **2. Rich CLI Integration**
```python
# Enhanced CLI with Rich formatting throughout
from rich.progress import track
from rich.panel import Panel
from rich.table import Table
from rich.syntax import Syntax

# All commands use consistent Rich formatting
# Progress bars, tables, syntax highlighting
# Professional CLI experience
```

## Expected Benefits

### **Before (v0.1.0 - Fragmented)**
```bash
# User needs to know internal structure
poetry run python -m miri_py.cli.lint
cd validation-frameworks/agent-code-quality/
poetry run python cli/comparison_report.py

# Inconsistent interfaces and discovery
```

### **After (v0.2.0 - Unified)**
```bash
# Intuitive, discoverable commands
miri --help                    # See all capabilities
miri analyze-code ./package    # Code quality analysis
miri compare-agents --help     # Agent comparison options
miri doctor                    # System health check

# Professional, consistent experience
```

## Implementation Tasks

### **Week 1: Core Infrastructure** ✅ COMPLETE
- ✅ Create unified CLI entry point (`miri_py.cli.main`)
- ✅ Migrate existing commands to new structure
- ✅ Implement Rich-based help and formatting
- ✅ Update poetry console scripts

### **Week 2: New Quality Commands** ✅ COMPLETE
- ✅ Implement `miri analyze-code` command
- ✅ Implement `miri compare-agents` command  
- ✅ Implement `miri quality-report` command
- ✅ Add system utilities (`doctor`, `upgrade-metadata`)

### **Week 3: Integration & Testing** 🚧 IN PROGRESS
- ✅ Integrate with existing MIRI validation pipeline
- ❌ **BLOCKED**: Comprehensive testing of all commands (test failures)
- ❌ **BLOCKED**: Update documentation and examples
- ❌ **BLOCKED**: CLI performance optimization

### **CURRENT BLOCKERS (Need Resolution)**
- ❌ **Test Failures**: Existing tests reference old `cli` command instead of `miri`
- ❌ **Import Errors**: Tests import `LinterResult` instead of `ValidationResult`
- ❌ **Coverage Drop**: New command structure not covered by tests
- ❌ **Integration Issues**: Some command wrappers may have incorrect function calls

## Success Metrics

### **Usability Improvements**
- [ ] Single `miri` command provides all functionality
- [ ] Intuitive command discovery through help system
- [ ] Consistent Rich-formatted output across all commands
- [ ] Sub-second response time for help and simple commands

### **Functionality Integration**
- [ ] All existing MIRI capabilities accessible through unified CLI
- [ ] New quality analysis commands working end-to-end
- [ ] Agent comparison integrated into main CLI
- [ ] Smooth upgrade path from v0.1.0 to v0.2.0

## Deliverables

### **Core CLI Infrastructure**
- [ ] Unified `miri` command entry point
- [ ] Categorized command structure (validation, quality, generation, maintenance)
- [ ] Rich-formatted help and output
- [ ] Console script configuration

### **New Quality Analysis Commands**
- [ ] `miri analyze-code` - Code quality analysis
- [ ] `miri compare-agents` - Agent performance comparison
- [ ] `miri quality-report` - Report generation
- [ ] `miri doctor` - System diagnostics

### **Integration & Migration**
- [ ] All existing commands migrated to new structure
- [ ] Backward compatibility maintained
- [ ] Updated documentation and examples
- [ ] Migration guide from old CLI structure

---

**Integration Point**: This phase creates the unified CLI interface for all MIRI v0.2.0 capabilities, making the tool suite more discoverable and professional.

**Next**: Integration with Phase 2.7 (Real Quality Assessment) for comprehensive validation framework.
