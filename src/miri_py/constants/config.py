"""Configuration keys and defaults."""

from pathlib import Path
from typing import Final

from .metadata import AGENT_METADATA_DIR

# Default Values
DEFAULT_APP_NAME: Final[str] = "miri-py"
DEFAULT_DEBUG: Final[bool] = False
DEFAULT_LOG_LEVEL: Final[str] = "INFO"

DEFAULT_SCHEMA_DIR: Final[Path] = Path("schemas")
#: Where generated metadata goes when nothing computes a better answer.
#: Spelled from AGENT_METADATA_DIR rather than as a literal, because the
#: literal `miri-metadata` stood here while the generator wrote
#: `agent-metadata`: the validator's matching copy made it report "No
#: agent-metadata directory found" against projects whose metadata was
#: there all along, and graded every one of them `partial`. The live
#: path is `MiriGenerator._determine_metadata_directory`, which returns
#: the package's agent-metadata/ for a source tree and .dist-info for an
#: installed one; this default is what remains when neither applies.
DEFAULT_OUTPUT_DIR: Final[Path] = Path(AGENT_METADATA_DIR)
DEFAULT_CACHE_DIR: Final[Path] = Path.home() / ".cache" / "miri-py"

# Default Validation Settings
DEFAULT_VALIDATION_LEVEL: Final[str] = "standard"
DEFAULT_MAX_ERRORS: Final[int] = 10
DEFAULT_TIMEOUT_SECONDS: Final[int] = 30

# Default Feature Settings
DEFAULT_ENABLE_CACHING: Final[bool] = True
DEFAULT_AUTO_FIX: Final[bool] = False

# Environment Variable Prefixes
ENV_PREFIX: Final[str] = "MIRI_"
