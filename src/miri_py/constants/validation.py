"""Validation rules and error constants."""

from enum import StrEnum
from typing import Final

# A `class StrEnum(str, Enum)` shim stood here, labelled "Python < 3.11
# compatibility" — and shadowed the real `enum.StrEnum` imported on the
# line above it. The project requires 3.11, where `StrEnum` landed, so
# the shim could never be needed; it only changed behaviour. The two
# differ: `str()` and f-string interpolation give the member's value
# under `enum.StrEnum` and "ClassName.MEMBER" under the mixin, so every
# enum in this module formatted itself the wrong way.


# Validation Levels
class ValidationLevel(StrEnum):
    """Validation strictness levels."""

    BASIC = "basic"
    STANDARD = "standard"
    STRICT = "strict"


# Compliance Levels
class ComplianceLevel(StrEnum):
    """MIRI compliance levels."""

    NONE = "none"
    MINIMAL = "minimal"
    BASIC = "basic"
    PARTIAL = "partial"
    FULL = "full"
    ENHANCED = "enhanced"


# Validation Rules
REQUIRED_DIRECTORIES: Final[list[str]] = ["src", "tests", "docs"]


# The extensions a README may carry, including none at all.
README_EXTENSIONS: Final[tuple[str, ...]] = (".md", ".rst", ".txt", "")

# How pip is asked where its wheel cache lives.
PIP_CACHE_DIR_COMMAND: Final[tuple[str, ...]] = ("pip", "cache", "dir")
