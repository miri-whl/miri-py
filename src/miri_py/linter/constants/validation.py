"""Validation layer and rule constants for the MIRI linter."""

from enum import StrEnum
from typing import Final

# Validation Layers
VALIDATION_LAYER_EXTERNAL_TOOLS: Final[str] = "external_tools"
VALIDATION_LAYER_STANDARD: Final[str] = "standard_whl"
VALIDATION_LAYER_MIRI: Final[str] = "miri_compliance"
VALIDATION_LAYER_QUALITY: Final[str] = "quality_assessment"
VALIDATION_LAYER_BEST_PRACTICES: Final[str] = "best_practices"


# Package Types
class WheelDiscoveryMode(StrEnum):
    """How hard to try to find a wheel for an installed package.

    These were four bare strings — "auto", "skip", "download",
    "required" — compared at three call sites, next to predicates on
    `PackageInfo`. The asymmetry was the tell: one side of
    `if package_info.is_installed and wheel_mode != "skip"` asked an
    object a question and the other compared a literal.

    The `--wheel-mode` flag that supplied anything but the default lived
    on `cli/lint.py`, which was deleted as an orphan, so every caller now
    passes AUTO. The vocabulary is typed anyway: it is a public parameter
    of `MIRILinter.validate`, and an untyped closed set is how the
    package-type spellings came to disagree.
    """

    # Find a wheel if one is readily available; do not go to the network.
    AUTO = "auto"
    # Do not look at all. Validate the installed tree as it stands.
    SKIP = "skip"
    # Fetch one if it is not already present.
    DOWNLOAD = "download"
    # A wheel is mandatory; failing to find one is an error, not a
    # degraded result.
    REQUIRED = "required"

    @property
    def skips_discovery(self) -> bool:
        """Whether to leave the installed tree alone.

        Returns:
            True when no wheel should be looked for.
        """
        return self is WheelDiscoveryMode.SKIP

    @property
    def allows_download(self) -> bool:
        """Whether fetching a missing wheel is permitted.

        Returns:
            True only for DOWNLOAD. Note the caller may also enable this
            with a separate `download_wheel` flag — two ways to say one
            thing, which is worth collapsing when the CLI surface that
            fed them returns.
        """
        return self is WheelDiscoveryMode.DOWNLOAD

    @property
    def requires_wheel(self) -> bool:
        """Whether a missing wheel is a failure rather than a degradation.

        Returns:
            True only for REQUIRED.
        """
        return self is WheelDiscoveryMode.REQUIRED


class PackageType(StrEnum):
    """What kind of thing is being linted.

    These were three `Final[str]` constants plus a fourth value invented
    at one call site (`package_type="error"`). The constants were also
    wrong: INSTALLED read `"installed_package"` while every rule's
    `applies_to` list says `"installed"`, and rule dispatch is
    `if package_info.package_type not in rule.applies_to: continue` — so
    an installed package matched **zero of sixteen rules**, silently.

    An enum makes the two sides share one spelling by construction.
    """

    WHEEL = "wheel"
    SOURCE = "source"
    INSTALLED = "installed"
    # Neither of the next two is a kind of package, and they are not the
    # same thing. ERROR is what a minimal PackageInfo carries when
    # detection itself failed — nothing was established. UNKNOWN is a
    # real artifact that was examined and is none of the three above, a
    # `.tar.gz` say. Both were undeclared values passed at call sites,
    # which is a value nothing can check.
    ERROR = "error"
    UNKNOWN = "unknown"

    @property
    def is_analysable(self) -> bool:
        """Whether there is a real artifact behind this.

        Returns:
            False for ERROR and UNKNOWN — nothing was established in the
            first case, and nothing is handled in the second.
        """
        return self not in _NOT_ANALYSABLE


_NOT_ANALYSABLE: Final[frozenset[PackageType]] = frozenset(
    {PackageType.ERROR, PackageType.UNKNOWN}
)

PACKAGE_TYPE_WHEEL: Final[str] = PackageType.WHEEL
PACKAGE_TYPE_SOURCE: Final[str] = PackageType.SOURCE
PACKAGE_TYPE_INSTALLED: Final[str] = PackageType.INSTALLED
