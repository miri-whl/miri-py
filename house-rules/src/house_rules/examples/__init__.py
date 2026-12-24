"""Runnable examples of house-rules, each building its own repo in a temp folder."""

from __future__ import annotations

from house_rules.catalog import read_manifest, shipped_dir
from house_rules.constants import MANIFEST_FILE


def shipped_rules_off() -> str:
    """The `off` line that turns every shipped rule off.

    Each example shows one thing with a local rule of its own, so it turns
    the shipped rules off to keep its report to that rule. A real repo keeps
    them on.

    Returns:
        An `off = [...]` line for `house-rules.toml`, ending in a newline.
    """
    ids = ", ".join(
        f'"{rule.id}"' for rule in read_manifest(shipped_dir() / MANIFEST_FILE)
    )
    return f"off = [{ids}]\n"
