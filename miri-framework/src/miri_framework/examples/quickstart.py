"""Wire the kernel to a product

The framework hardcodes no product. Before it can score anything it has
to be told where one product's definitions, policy, rules and schemas
live, and that wiring is the first thing a new adopter gets wrong. This
builds it in memory, installs it, and reads it back, so the shape is
visible without a product on disk.

What it deliberately stops short of is running a family. That needs the
committee's definitions on disk, verified against a recorded content
hash and a weight sum of 100 — a real product, not a sketch. The
registry refuses anything less, which is the point of it. See
``docs/booting_a_product.md`` for the rest of the path.

Usage:
    python -m miri_framework.examples.quickstart

Steps:
- Declare the product and its check family.
- Load the registry.
- Read the wiring back.

Category: general
Complexity: beginner
Tags: quickstart, wiring, kernel
Estimated time: 5 minutes
Prerequisites: none
Related patterns: grade_a_run, score_conformance
Key points:
- Name the product, then the family — wiring is declared, not discovered.
- A family's weights must total 100 or the registry refuses to load it.
- Check identity comes from the standard's package; never invent an ID.
"""

from __future__ import annotations

from pathlib import Path
from typing import Final

from miri_framework.config import (
    FamilyConfig,
    FrameworkConfig,
    FrameworkConfigError,
    configure,
    current,
)
from miri_framework.engine.families import CheckTarget

#: Where a real product's data would sit, relative to its package root.
PRODUCT_ROOT: Final[Path] = Path("site-packages") / "demo_product"


def sketch_wiring() -> FrameworkConfig:
    """The wiring a product declares, as ``miri.yaml`` would carry it.

    Every path here would resolve against the product package's own
    installed directory, so the wiring travels inside the wheel rather
    than being supplied by whoever happens to run the tool.

    Returns:
        The configuration, unvalidated — installing it is a separate
        step, and running a family against it would be a third.
    """
    wheel_family = FamilyConfig(
        name=CheckTarget.PYTHON_WHEEL.value,
        definitions_dir=PRODUCT_ROOT / "checks" / "data",
        rules_dir=PRODUCT_ROOT / "policy" / "rules" / "python-wheel",
    )
    # A behavioural family also declares how to invoke the subject under
    # test; an artifact family opens a file instead and leaves it empty.
    cli_family = FamilyConfig(
        name=CheckTarget.CLI.value,
        definitions_dir=PRODUCT_ROOT / "checks" / "data" / "cli",
        rules_dir=PRODUCT_ROOT / "policy" / "rules" / "cli",
        subject=("{python}", "-m", "demo_product"),
    )
    return FrameworkConfig(
        family=CheckTarget.PYTHON_WHEEL.value,
        definitions_dir=PRODUCT_ROOT / "checks" / "data",
        policy_dir=PRODUCT_ROOT / "policy",
        rules_dir=PRODUCT_ROOT / "policy" / "rules" / "python-wheel",
        schemas_dir=PRODUCT_ROOT / "schemas",
        expected_active_checks=43,
        expected_total_weight=100,
        assets_package="demo_product",
        logo_filename="logo.png",
        product_distribution="demo-product",
        families={wheel_family.name: wheel_family, cli_family.name: cli_family},
    )


def install(config: FrameworkConfig) -> FrameworkConfig:
    """Install wiring for this process and read back what took effect.

    Args:
        config: The wiring to install.

    Returns:
        The configuration the engine will now use.

    Raises:
        FrameworkConfigError: When nothing is configured — the engine
            refuses to guess where a family's data lives.
    """
    configure(config)
    return current()


def main() -> None:
    """Install a sketch of product wiring and describe what it declares."""
    print("the four families the standard scores:")
    for target in CheckTarget:
        print(f"  {target.value:14s} definitions under data/{target.subdir or '.'}")

    # Reading the wiring back is the check that matters: an engine that
    # was never configured raises rather than falling back to a default,
    # because a guessed location produces a confident wrong answer.
    try:
        installed = install(sketch_wiring())
    except FrameworkConfigError as error:
        print(f"not configured: {error}")
        return

    print(f"\nconfigured for family {installed.family!r}:")
    print(f"  definitions      {installed.definitions_dir}")
    print(f"  policy           {installed.policy_dir}")
    print(f"  rules            {installed.rules_dir}")
    print(f"  schemas          {installed.schemas_dir}")
    print(
        f"  registry expects {installed.expected_active_checks} active checks "
        f"summing to {installed.expected_total_weight}"
    )

    print("\ndeclared families:")
    for name in sorted(installed.families):
        family = installed.family_config(name)
        how = " ".join(family.subject) if family.subject else "reads an artifact"
        print(f"  {name:14s} {how}")

    # Asking for a family nobody declared is an error, not an empty run:
    # absent wiring is not default wiring.
    try:
        installed.family_config("surface")
    except FrameworkConfigError as error:
        print(f"\nundeclared family refused: {error}")

    print(
        "\nwiring is in place; scoring a real family needs the committee's "
        "definitions on disk — see docs/booting_a_product.md"
    )


if __name__ == "__main__":
    main()
