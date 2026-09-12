"""Removed 2026-09-11 from src/miri_py/core/types.py.

See README.md in this directory.
"""

APIIndex = dict[str, APIItem]

StringDict = dict[str, str]

StringList = list[str]

OptionalString = str | None

# File path types
FilePath = Path

DirectoryPath = Path

# Validation types
ErrorList = list[str]

WarningList = list[str]

SuggestionList = list[str]

# Metadata types.
#
# `ConfigDict = dict[str, JsonValue]` stood here, one name away from
# pydantic's `ConfigDict`, which this codebase uses in some forty model
# definitions — including two in this module now. Nothing imported the
# alias; anything that had would have got a plain dict where it meant a
# model config, or shadowed the real one on a star import.
MetadataDict = dict[str, JsonValue]

ConfigMapping = dict[str, JsonValue]

EnvironmentDict = dict[str, str]
