"""CLI command and option constants."""

from enum import StrEnum
from typing import Final

# Command Names
CLI_COMMAND_INIT: Final[str] = "init"
CLI_COMMAND_VALIDATE: Final[str] = "validate"
CLI_COMMAND_GENERATE: Final[str] = "generate"
CLI_COMMAND_LINT: Final[str] = "lint"
CLI_COMMAND_CHECK: Final[str] = "check"
CLI_COMMAND_BUILD: Final[str] = "build"
CLI_COMMAND_SERVE: Final[str] = "serve"

# Option Flags (Long Form)
CLI_OPTION_VERBOSE: Final[str] = "--verbose"
CLI_OPTION_QUIET: Final[str] = "--quiet"
CLI_OPTION_HELP: Final[str] = "--help"
CLI_OPTION_VERSION: Final[str] = "--version"
CLI_OPTION_FORCE: Final[str] = "--force"
CLI_OPTION_STRICT: Final[str] = "--strict"
CLI_OPTION_OUTPUT: Final[str] = "--output"
CLI_OPTION_OUTPUT_DIR: Final[str] = "--output-dir"
CLI_OPTION_PROJECT_PATH: Final[str] = "--project-path"
CLI_OPTION_PACKAGE_NAME: Final[str] = "--package-name"
CLI_OPTION_TEMPLATE: Final[str] = "--template"
CLI_OPTION_COMPLIANCE_LEVEL: Final[str] = "--compliance-level"
CLI_OPTION_FIX_AUTO: Final[str] = "--fix-auto"
CLI_OPTION_METADATA_ONLY: Final[str] = "--metadata-only"
CLI_OPTION_SCHEMAS_ONLY: Final[str] = "--schemas-only"
CLI_OPTION_EXAMPLES_ONLY: Final[str] = "--examples-only"
CLI_OPTION_MANIFEST_ONLY: Final[str] = "--manifest-only"
CLI_OPTION_PATTERNS_ONLY: Final[str] = "--patterns-only"
CLI_OPTION_FROM_TESTS: Final[str] = "--from-tests"
CLI_OPTION_INCLUDE_API_GRAPH: Final[str] = "--include-api-graph"
CLI_OPTION_ANALYZE_COMPLEXITY: Final[str] = "--analyze-complexity"
CLI_OPTION_SUMMARY: Final[str] = "--summary"
CLI_OPTION_CI: Final[str] = "--ci"
CLI_OPTION_WHEEL_ONLY: Final[str] = "--wheel-only"
CLI_OPTION_VALIDATE_FIRST: Final[str] = "--validate-first"
CLI_OPTION_PORT: Final[str] = "--port"
CLI_OPTION_WATCH: Final[str] = "--watch"

# Option Short Forms
CLI_SHORT_VERBOSE: Final[str] = "-v"
CLI_SHORT_QUIET: Final[str] = "-q"
CLI_SHORT_HELP: Final[str] = "-h"

# Help Option Names
CLI_HELP_OPTION_NAMES: Final[list[str]] = [CLI_SHORT_HELP, CLI_OPTION_HELP]

# CLI Program Names
CLI_PROG_NAME: Final[str] = "miri"
CLI_PROG_NAME_FULL: Final[str] = "miri-py"

# CLI Version
CLI_VERSION: Final[str] = "0.1.0"

# Context Keys
CLI_CONTEXT_VERBOSE: Final[str] = "verbose"
CLI_CONTEXT_QUIET: Final[str] = "quiet"
CLI_CONTEXT_CONSOLE: Final[str] = "CONSOLE"


# Template Types
class InitTemplate(StrEnum):
    """The project templates `miri init` can scaffold.

    These were three `Final[str]` constants used by nothing, while
    `cli/init.py` spelled the values out as literals at five sites — and
    inconsistently, `("advanced", "sdk")` at two and
    `["advanced", "sdk"]` at a third. A constant nothing references does
    not prevent a misspelling; only the type does.

    The "richer than basic" grouping is a property of the templates, so
    it is stated here once rather than re-derived at each call site.
    """

    BASIC = "basic"
    ADVANCED = "advanced"
    SDK = "sdk"

    def scaffolds_extras(self) -> bool:
        """Whether this template lays down the advanced extras.

        Returns:
            True for every template richer than `BASIC`.
        """
        return self is not InitTemplate.BASIC

    @classmethod
    def of(cls, name: str) -> "InitTemplate":
        """The template a name selects, falling back to `BASIC`.

        `init` takes the name as a bare `str` from the CLI, so an
        unrecognised value has to resolve to something. It resolves to
        the least surprising template rather than raising, which is
        what the literal comparisons did implicitly.

        Args:
            name: The `--template` value.

        Returns:
            The matching template, or `BASIC`.
        """
        return next((t for t in cls if t.value == name), cls.BASIC)


CLI_TEMPLATE_BASIC: Final[str] = InitTemplate.BASIC.value
CLI_TEMPLATE_ADVANCED: Final[str] = InitTemplate.ADVANCED.value
CLI_TEMPLATE_SDK: Final[str] = InitTemplate.SDK.value

# Output Formats
CLI_OUTPUT_TEXT: Final[str] = "text"
CLI_OUTPUT_JSON: Final[str] = "json"

# Compliance Levels
CLI_COMPLIANCE_MINIMAL: Final[str] = "minimal"
CLI_COMPLIANCE_PARTIAL: Final[str] = "partial"
CLI_COMPLIANCE_FULL: Final[str] = "full"

# Default Values
DEFAULT_PORT: Final[int] = 8080
DEFAULT_TEMPLATE: Final[str] = CLI_TEMPLATE_BASIC
DEFAULT_COMPLIANCE_LEVEL: Final[str] = CLI_COMPLIANCE_PARTIAL
DEFAULT_OUTPUT_FORMAT: Final[str] = CLI_OUTPUT_TEXT

# Environment opt-in for the --execute confirmation gate (non-interactive
# runs must consent explicitly; a stderr warning is not consent).
ENV_MIRI_EXECUTE: Final[str] = "MIRI_EXECUTE"
ENV_FLAG_ENABLED: Final[str] = "1"
