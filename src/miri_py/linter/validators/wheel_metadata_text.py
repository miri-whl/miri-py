"""Reading a wheel METADATA file as headers.

Moved out of `standard_whl` when flattening pushed that file back over
the 700-line cap.
"""

from __future__ import annotations

from typing import Final

METADATA_FIELD_SEPARATOR: Final[str] = ":"


def _metadata_fields(content: str) -> dict[str, str]:
    """The single-line headers a METADATA file declares.

    First occurrence wins, which is what the scan this replaces did by
    overwriting — it read every line and kept the last. The difference
    only shows for a malformed file declaring a field twice.

    Args:
        content: The METADATA file's text.

    Returns:
        Its headers, by name.
    """
    fields: dict[str, str] = {}
    for line in content.splitlines():
        name, separator, value = line.partition(METADATA_FIELD_SEPARATOR)
        if separator and name and not name[0].isspace():
            fields.setdefault(name.strip(), value.strip())
    return fields
